from __future__ import annotations

"""Unified retrieval helpers for AskNexa Q&A and synthesis pipelines."""

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.orm import Document
from app.services.section_chunker import parse_section_index
from app.services.vector_store import list_document_chunks, search_similar

settings = get_settings()

SYNTHESIS_KEYWORDS = (
    "slides",
    "slide deck",
    "brochure",
    "website",
    "web page",
    "landing page",
    "flyer",
    "marketing content",
    "create a",
    "generate a",
    "build a",
    "all sections",
    "complete overview",
    "company deck",
    "page content",
)


def is_synthesis_request(message: str) -> bool:
    """Detect broad content-generation requests that need section coverage."""
    lower = message.lower()
    return any(keyword in lower for keyword in SYNTHESIS_KEYWORDS)


PRESENTATION_DECK_KEYWORDS = (
    "presentation",
    "slide deck",
    "slides",
    "slide outline",
    "powerpoint",
    "pptx",
    "ppt ",
    "presentation deck",
    "presentation outline",
    "company deck",
    "pitch deck",
)

_PRESENTATION_QUESTION_PREFIXES = (
    "what is",
    "what are",
    "how do",
    "how does",
    "how to",
    "explain",
    "tell me about",
    "describe",
    "why is",
    "why are",
    "can you explain",
)


def is_presentation_deck_request(message: str) -> bool:
    """Detect requests that should produce AskNexa presentation-format output."""
    lower = message.lower().strip()
    if any(lower.startswith(prefix) for prefix in _PRESENTATION_QUESTION_PREFIXES):
        return False
    if any(keyword in lower for keyword in PRESENTATION_DECK_KEYWORDS):
        return True
    if re.search(r"\b\d+\s*[- ]?slides?\b", lower):
        return True
    if "deck" in lower and any(
        word in lower for word in ("create", "generate", "build", "make", "company", "pitch")
    ):
        return True
    return False


async def load_document_sections(
    db: AsyncSession,
    document_ids: list[int],
    user_id: int,
) -> list[dict]:
    """Load merged section outlines from one or more documents."""
    if not document_ids:
        return []

    result = await db.execute(
        select(Document).where(
            Document.id.in_(document_ids),
            Document.uploaded_by == user_id,
            Document.status == "indexed",
        )
    )
    documents = list(result.scalars().all())
    merged: list[dict] = []

    for doc in documents:
        index = parse_section_index(doc.section_index)
        for section in index.get("sections", []):
            merged.append(
                {
                    "title": section.get("title", "Document"),
                    "level": section.get("level", 0),
                    "document_id": doc.id,
                    "filename": doc.original_name,
                    "chunk_start": section.get("chunk_start", 0),
                    "chunk_end": section.get("chunk_end", 0),
                }
            )

    if merged:
        return merged[: settings.synthesis_max_sections]

    for doc in documents:
        chunks = list_document_chunks(doc.id, user_id)
        sections_seen: set[str] = set()
        for chunk in chunks:
            title = chunk["metadata"].get("section_title", "Document")
            if title in sections_seen:
                continue
            sections_seen.add(title)
            merged.append(
                {
                    "title": title,
                    "level": int(chunk["metadata"].get("heading_level", 0)),
                    "document_id": doc.id,
                    "filename": doc.original_name,
                }
            )

    return merged[: settings.synthesis_max_sections]


async def load_document_keywords(
    db: AsyncSession,
    document_ids: list[int],
    user_id: int,
) -> list[str]:
    result = await db.execute(
        select(Document).where(
            Document.id.in_(document_ids),
            Document.uploaded_by == user_id,
        )
    )
    keywords: list[str] = []
    for doc in result.scalars().all():
        index = parse_section_index(doc.section_index)
        for kw in index.get("keywords", []):
            if kw not in keywords:
                keywords.append(kw)
    return keywords


def retrieve_for_qa(
    query: str,
    user_id: int,
    document_ids: list[int] | None = None,
    document_keywords: list[str] | None = None,
) -> list[dict]:
    return search_similar(
        query,
        user_id,
        top_k=settings.top_k_results,
        document_ids=document_ids,
        document_keywords=document_keywords,
        hybrid=True,
    )


def retrieve_for_section(
    section: dict,
    query: str,
    user_id: int,
    document_keywords: list[str] | None = None,
) -> list[dict]:
    document_id = section["document_id"]
    section_title = section["title"]
    chunks = search_similar(
        f"{section_title}. {query}",
        user_id,
        top_k=settings.synthesis_chunks_per_section,
        document_ids=[document_id],
        section_title=section_title,
        document_keywords=document_keywords,
        hybrid=True,
    )
    if chunks:
        return chunks
    return list_document_chunks(document_id, user_id, section_title=section_title)[
        : settings.synthesis_chunks_per_section
    ]
