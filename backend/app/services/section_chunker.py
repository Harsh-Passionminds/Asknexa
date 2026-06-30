from __future__ import annotations

"""Section-first chunking for AskNexa RAG ingestion."""

import json
from dataclasses import dataclass

from app.config import get_settings
from app.services.chunker import chunk_text
from app.services.structured_document import DocumentBlock, StructuredDocument

settings = get_settings()


@dataclass
class IndexedChunk:
    """A chunk ready for vector indexing with section metadata."""

    text: str
    section_title: str
    heading_level: int
    chunk_index: int
    section_chunk_index: int
    page_number: int | None = None
    keywords: str = ""


def _split_at_sentence_boundary(text: str, max_size: int) -> list[str]:
    """Split long section text preferring sentence boundaries."""
    if len(text) <= max_size:
        return [text] if text.strip() else []

    parts: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + max_size, len(text))
        if end < len(text):
            boundary = text.rfind(". ", start, end)
            if boundary > start + max_size // 2:
                end = boundary + 1
        piece = text[start:end].strip()
        if piece:
            parts.append(piece)
        if end >= len(text):
            break
        start = max(end - settings.section_chunk_overlap, start + 1)
    return parts


def chunk_structured_document(document: StructuredDocument) -> tuple[list[IndexedChunk], str]:
    """Chunk a structured document by section and build a section index JSON."""
    size = settings.section_chunk_size
    grouped: dict[str, list[DocumentBlock]] = {}
    for block in document.blocks:
        grouped.setdefault(block.section_title, []).append(block)

    indexed_chunks: list[IndexedChunk] = []
    sections_meta: list[dict] = []
    global_index = 0

    for section_title, blocks in grouped.items():
        section_start = global_index
        section_text_parts = [b.text for b in blocks if b.heading_level == 0 or len(b.text) > len(section_title) + 2]
        if not section_text_parts:
            section_text_parts = [b.text for b in blocks]

        section_text = "\n\n".join(section_text_parts).strip()
        if not section_text:
            continue

        heading_level = next((b.heading_level for b in blocks if b.heading_level > 0), 0)
        page_number = next((b.page_number for b in blocks if b.page_number), None)
        section_keywords = ",".join(
            kw for kw in document.keywords if kw.lower() in section_text.lower() or kw == section_title
        )[:500]

        sub_chunks = _split_at_sentence_boundary(section_text, size)
        if not sub_chunks:
            sub_chunks = chunk_text(section_text, chunk_size=size, chunk_overlap=settings.section_chunk_overlap)

        for section_chunk_index, text in enumerate(sub_chunks):
            indexed_chunks.append(
                IndexedChunk(
                    text=text,
                    section_title=section_title,
                    heading_level=heading_level,
                    chunk_index=global_index,
                    section_chunk_index=section_chunk_index,
                    page_number=page_number,
                    keywords=section_keywords,
                )
            )
            global_index += 1

        sections_meta.append(
            {
                "title": section_title,
                "level": heading_level,
                "chunk_start": section_start,
                "chunk_end": global_index - 1,
                "chunk_count": global_index - section_start,
            }
        )

    section_index = json.dumps(
        {
            "sections": sections_meta,
            "keywords": document.keywords,
            "version": 1,
            "ocr": (
                document.ocr_stats.to_dict()
                if document.ocr_stats and hasattr(document.ocr_stats, "to_dict")
                else None
            ),
        }
    )
    return indexed_chunks, section_index


def parse_section_index(raw: str | None) -> dict:
    """Parse stored section index JSON safely."""
    if not raw:
        return {"sections": [], "keywords": [], "version": 1}
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            data.setdefault("sections", [])
            data.setdefault("keywords", [])
            return data
    except json.JSONDecodeError:
        pass
    return {"sections": [], "keywords": [], "version": 1}
