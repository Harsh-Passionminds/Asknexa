from __future__ import annotations

"""AskNexa document upload with background processing."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user, sanitize_error_for_user
from app.core.documents import get_owned_document, list_user_documents
from app.core.progress import progress_tracker
from app.database import AsyncSessionLocal, get_db
from app.models.orm import Document, User, UserRole
from app.schemas import DocumentOutlineResponse, DocumentResponse, DocumentSectionResponse
from app.services.section_chunker import parse_section_index
from app.services.document_processor import DocumentProcessor
from app.services.ingestion import delete_document, ingest_document, reindex_document, save_upload_file

router = APIRouter(prefix="/documents", tags=["AskNexa Documents"])


async def _process_document_background(
    file_path,
    original_name: str,
    user_id: int,
    operation_id: str,
) -> None:
    """Background task for AskNexa document ingestion."""
    async with AsyncSessionLocal() as db:
        await ingest_document(db, file_path, original_name, user_id, operation_id)
        await db.commit()


async def _reindex_document_background(
    document_id: int,
    user_id: int,
    operation_id: str,
) -> None:
    """Background task to re-index an existing AskNexa document."""
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Document).where(
                Document.id == document_id,
                Document.uploaded_by == user_id,
            )
        )
        doc = result.scalar_one_or_none()
        if not doc:
            await progress_tracker.update(
                operation_id,
                100,
                "Document not found",
                done=True,
                success=False,
                error="Document not found",
            )
            return
        await reindex_document(db, doc, operation_id)
        await db.commit()


@router.get("/", response_model=list[DocumentResponse])
async def list_documents(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    response: Response,
):
    """List AskNexa documents uploaded by the current user only."""
    response.headers["Cache-Control"] = "no-store"
    return await list_user_documents(db, current_user.id)


@router.post("/upload")
async def upload_document(
    current_user: Annotated[User, Depends(get_current_user)],
    file: UploadFile = File(...),
):
    """Upload and process a document into AskNexa (returns operation_id for progress tracking)."""
    is_admin = current_user.role == UserRole.ADMIN

    if not file.filename or not DocumentProcessor.is_supported(file.filename):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. AskNexa supports: PDF, DOCX, TXT, XLSX, CSV",
        )

    operation_id = progress_tracker.create_operation()

    try:
        content = await file.read()
        file_path = await save_upload_file(content, file.filename, current_user.id)

        asyncio.create_task(
            _process_document_background(file_path, file.filename, current_user.id, operation_id)
        )

        return {"operation_id": operation_id, "message": "Document upload started"}

    except Exception as exc:
        detail = sanitize_error_for_user(exc, is_admin)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=detail) from exc


@router.delete("/{document_id}")
async def remove_document(
    document_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Delete a document from AskNexa (owner only)."""
    is_admin = current_user.role == UserRole.ADMIN
    doc = await get_owned_document(db, document_id, current_user)

    try:
        await delete_document(db, doc)
        return {"success": True, "message": "Document deleted"}
    except Exception as exc:
        detail = sanitize_error_for_user(exc, is_admin)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=detail) from exc


@router.post("/{document_id}/reindex")
async def reindex_existing_document(
    document_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Re-index an existing document with the latest section-aware pipeline."""
    is_admin = current_user.role == UserRole.ADMIN
    doc = await get_owned_document(db, document_id, current_user)

    if doc.status == "processing":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Document is already being processed",
        )

    operation_id = progress_tracker.create_operation()
    try:
        asyncio.create_task(
            _reindex_document_background(document_id, current_user.id, operation_id)
        )
        return {"operation_id": operation_id, "message": "Re-indexing started"}
    except Exception as exc:
        detail = sanitize_error_for_user(exc, is_admin)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=detail) from exc


@router.get("/{document_id}/outline", response_model=DocumentOutlineResponse)
async def get_document_outline(
    document_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Return section outline and keywords for an indexed document."""
    doc = await get_owned_document(db, document_id, current_user)
    index = parse_section_index(doc.section_index)
    sections = [
        DocumentSectionResponse(
            title=section.get("title", "Document"),
            level=int(section.get("level", 0)),
            document_id=doc.id,
            filename=doc.original_name,
            chunk_count=int(section.get("chunk_count", 0)),
        )
        for section in index.get("sections", [])
    ]
    return DocumentOutlineResponse(
        document_id=doc.id,
        filename=doc.original_name,
        sections=sections,
        keywords=index.get("keywords", []),
    )
