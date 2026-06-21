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
from app.services.vector_store import add_document_chunks, delete_document_chunks

settings = get_settings()


async def ingest_document(
    db: AsyncSession,
    file_path: Path,
    original_name: str,
    user_id: int,
    operation_id: str | None = None,
) -> Document:
    """Process and index a document into AskNexa RAG pipeline."""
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

    try:
        await progress_tracker.update(op_id, 10, "Extracting text from document...")

        if not DocumentProcessor.is_supported(original_name):
            raise ValueError(f"Unsupported file type: {file_path.suffix}")

        text = DocumentProcessor.extract_text(file_path)
        if not text.strip():
            raise ValueError("No text content could be extracted from document")

        await progress_tracker.update(op_id, 40, "Splitting document into chunks...")
        chunks = chunk_text(text)
        if not chunks:
            raise ValueError("Document produced no indexable chunks")

        await progress_tracker.update(op_id, 60, f"Generating embeddings for {len(chunks)} chunks...")
        delete_document_chunks(doc.id, user_id=user_id)
        add_document_chunks(
            doc.id,
            user_id,
            chunks,
            metadata={"filename": original_name, "file_type": doc.file_type},
        )

        await progress_tracker.update(op_id, 90, "Finalizing document index...")
        doc.status = "indexed"
        doc.chunk_count = len(chunks)
        doc.error_message = None

        await progress_tracker.update(op_id, 100, "Document indexed successfully", done=True, success=True)
        return doc

    except Exception as exc:
        doc.status = "failed"
        doc.error_message = str(exc)
        await progress_tracker.update(
            op_id, 100, "Document processing failed", done=True, success=False, error=str(exc)
        )
        return doc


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
    file_path = settings.uploads_dir / f"user_{doc.uploaded_by}" / doc.filename
    if not file_path.exists():
        file_path = settings.uploads_dir / doc.filename
    if file_path.exists():
        file_path.unlink()
    await db.delete(doc)
