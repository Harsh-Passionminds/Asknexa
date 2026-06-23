from __future__ import annotations

"""AskNexa document ownership helpers — per-user isolation."""

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.orm import Document, User


async def get_owned_document(
    db: AsyncSession,
    document_id: int,
    current_user: User,
) -> Document:
    """Return a document only if it belongs to the current AskNexa user."""
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    if doc.uploaded_by != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed to access this document")
    return doc


async def validate_owned_document_ids(
    db: AsyncSession,
    user_id: int,
    document_ids: list[int],
) -> list[int]:
    """Ensure every document ID belongs to the user; return deduplicated IDs."""
    if not document_ids:
        return []

    unique_ids = list(dict.fromkeys(document_ids))
    result = await db.execute(
        select(Document.id).where(
            Document.id.in_(unique_ids),
            Document.uploaded_by == user_id,
        )
    )
    owned = {row[0] for row in result.all()}
    missing = [doc_id for doc_id in unique_ids if doc_id not in owned]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="One or more selected documents are invalid or not accessible",
        )
    return unique_ids


async def list_user_documents(db: AsyncSession, user_id: int) -> list[Document]:
    """List documents owned by a specific AskNexa user."""
    result = await db.execute(
        select(Document)
        .where(Document.uploaded_by == user_id)
        .order_by(Document.created_at.desc())
    )
    return list(result.scalars().all())
