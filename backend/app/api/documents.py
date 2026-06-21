from __future__ import annotations

"""AskNexa document upload with background processing."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user, sanitize_error_for_user
from app.core.documents import get_owned_document, list_user_documents
from app.core.progress import progress_tracker
from app.database import AsyncSessionLocal, get_db
from app.models.orm import Document, User, UserRole
from app.schemas import DocumentResponse
from app.services.document_processor import DocumentProcessor
from app.services.ingestion import delete_document, ingest_document, save_upload_file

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
