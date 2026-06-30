from __future__ import annotations

"""AskNexa document ingestion pipeline."""

import uuid
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.progress import progress_tracker
from app.models.orm import Document
from app.services.chunker import chunk_text
from app.services.document_processor import DocumentProcessor
from app.services.section_chunker import chunk_structured_document
from app.services.structured_document import DocumentBlock, StructuredDocumentExtractor
from app.services.vector_store import add_document_chunks, delete_document_chunks

settings = get_settings()


def resolve_document_path(doc: Document) -> Path:
    """Return on-disk path for an uploaded document."""
    file_path = settings.uploads_dir / f"user_{doc.uploaded_by}" / doc.filename
    if file_path.exists():
        return file_path
    legacy_path = settings.uploads_dir / doc.filename
    return legacy_path


async def _index_document_record(
    db: AsyncSession,
    doc: Document,
    file_path: Path,
    operation_id: str,
    *,
    is_reindex: bool = False,
) -> Document:
    """Extract, chunk, and index content for an existing document row."""
    doc.status = "processing"
    doc.error_message = None
    await db.flush()

    try:
        await progress_tracker.update(operation_id, 10, "Extracting text and document structure...")

        if not DocumentProcessor.is_supported(doc.original_name):
            raise ValueError(f"Unsupported file type: {doc.file_type}")

        if not file_path.exists():
            raise FileNotFoundError(
                "Original file not found on disk. Upload the document again to replace it."
            )

        structured = StructuredDocumentExtractor.extract(file_path)
        if not structured.blocks:
            text = DocumentProcessor.extract_text(file_path)
            if not text.strip():
                raise ValueError("No text content could be extracted from document")
            structured.blocks = [DocumentBlock(text=text.strip(), section_title="Document")]

        from app.services.ocr_enrichment import enrich_structured_document_with_ocr

        structured = await enrich_structured_document_with_ocr(structured, file_path, operation_id)

        await progress_tracker.update(operation_id, 40, "Splitting document into section-aware chunks...")
        indexed_chunks, section_index = chunk_structured_document(structured)
        if not indexed_chunks:
            text = "\n\n".join(block.text for block in structured.blocks)
            plain_chunks = chunk_text(text)
            if not plain_chunks:
                raise ValueError("Document produced no indexable chunks")
            chunks_to_index = plain_chunks
            chunk_count = len(plain_chunks)
            section_index = None
        else:
            chunks_to_index = indexed_chunks
            chunk_count = len(indexed_chunks)

        await progress_tracker.update(
            operation_id, 60, f"Generating embeddings for {chunk_count} chunks..."
        )
        delete_document_chunks(doc.id, user_id=doc.uploaded_by)
        add_document_chunks(
            doc.id,
            doc.uploaded_by,
            chunks_to_index,
            metadata={"filename": doc.original_name, "file_type": doc.file_type},
        )

        await progress_tracker.update(operation_id, 90, "Finalizing document index...")
        doc.status = "indexed"
        doc.chunk_count = chunk_count
        doc.section_index = section_index
        doc.error_message = None

        done_msg = (
            "Document re-indexed with latest section-aware indexing"
            if is_reindex
            else "Document indexed successfully"
        )
        if structured.ocr_stats and getattr(structured.ocr_stats, "images_indexed", 0) > 0:
            stats = structured.ocr_stats
            done_msg = (
                f"{done_msg} "
                f"(image text: {stats.images_indexed} of {stats.images_found} images)"
            )

        await progress_tracker.update(
            operation_id, 100, done_msg, done=True, success=True
        )
        return doc

    except Exception as exc:
        doc.status = "failed"
        doc.error_message = str(exc)
        await progress_tracker.update(
            operation_id,
            100,
            "Document processing failed",
            done=True,
            success=False,
            error=str(exc),
        )
        return doc


async def ingest_document(
    db: AsyncSession,
    file_path: Path,
    original_name: str,
    user_id: int,
    operation_id: str | None = None,
) -> Document:
    """Process and index a new upload into AskNexa RAG pipeline."""
    op_id = operation_id or progress_tracker.create_operation()

    doc = Document(
        filename=file_path.name,
        original_name=original_name,
        file_type=file_path.suffix.lower(),
        status="processing",
        uploaded_by=user_id,
    )
    db.add(doc)
    await db.flush()

    return await _index_document_record(db, doc, file_path, op_id)


async def reindex_document(
    db: AsyncSession,
    doc: Document,
    operation_id: str | None = None,
) -> Document:
    """Re-index an existing document from its stored file."""
    op_id = operation_id or progress_tracker.create_operation()
    file_path = resolve_document_path(doc)
    return await _index_document_record(db, doc, file_path, op_id, is_reindex=True)


async def save_upload_file(content: bytes, original_name: str, user_id: int) -> Path:
    """Save uploaded file to AskNexa user-specific uploads directory."""
    user_dir = settings.uploads_dir / f"user_{user_id}"
    user_dir.mkdir(parents=True, exist_ok=True)
    ext = Path(original_name).suffix
    filename = f"{uuid.uuid4().hex}{ext}"
    file_path = user_dir / filename
    file_path.write_bytes(content)
    return file_path


async def delete_document(db: AsyncSession, doc: Document) -> None:
    """Remove document from AskNexa storage and vector index."""
    delete_document_chunks(doc.id, user_id=doc.uploaded_by)
    file_path = resolve_document_path(doc)
    if file_path.exists():
        file_path.unlink()
    await db.delete(doc)
