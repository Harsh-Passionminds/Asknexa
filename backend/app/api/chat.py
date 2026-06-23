from __future__ import annotations

"""AskNexa chat and session API routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.auth import get_current_user, sanitize_error_for_user
from app.core.documents import validate_owned_document_ids
from app.database import get_db
from app.models.orm import ChatMessage, ChatSession, User, UserRole
from app.schemas import (
    ChatMessageResponse,
    ChatRequest,
    ChatResponse,
    ChatSessionResponse,
    MarketingTemplateRequest,
)
from app.services.marketing_templates import build_marketing_prompt, get_template_list
from app.services.rag_service import build_rag_context, generate_chat_response

router = APIRouter(prefix="/chat", tags=["AskNexa Chat"])


@router.get("/sessions", response_model=list[ChatSessionResponse])
async def list_sessions(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """List all AskNexa chat sessions for current user."""
    result = await db.execute(
        select(ChatSession)
        .where(ChatSession.user_id == current_user.id)
        .order_by(ChatSession.updated_at.desc())
    )
    return result.scalars().all()


@router.get("/sessions/{session_id}", response_model=list[ChatMessageResponse])
async def get_session_messages(
    session_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Get messages for an AskNexa chat session."""
    result = await db.execute(
        select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.user_id == current_user.id,
        )
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    msg_result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at)
    )
    return msg_result.scalars().all()


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Delete an AskNexa chat session."""
    result = await db.execute(
        select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.user_id == current_user.id,
        )
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    await db.delete(session)
    return {"success": True}


@router.post("/send", response_model=ChatResponse)
async def send_message(
    request: ChatRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Send a message and get AskNexa AI response."""
    is_admin = current_user.role == UserRole.ADMIN
    document_ids: list[int] | None = None
    if request.use_rag and request.document_ids:
        document_ids = await validate_owned_document_ids(db, current_user.id, request.document_ids)
    try:
        session, user_msg, assistant_msg = await generate_chat_response(
            db,
            current_user.id,
            request.message,
            session_id=request.session_id,
            use_rag=request.use_rag,
            document_ids=document_ids,
        )
        return ChatResponse(
            session_id=session.id,
            message=ChatMessageResponse.model_validate(user_msg),
            assistant_message=ChatMessageResponse.model_validate(assistant_msg),
        )
    except Exception as exc:
        detail = sanitize_error_for_user(exc, is_admin)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=detail) from exc


@router.get("/templates")
async def list_marketing_templates(
    current_user: Annotated[User, Depends(get_current_user)],
):
    """List available AskNexa marketing document templates."""
    return get_template_list()


@router.post("/generate-marketing", response_model=ChatResponse)
async def generate_marketing(
    request: MarketingTemplateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Generate marketing content using AskNexa templates."""
    is_admin = current_user.role == UserRole.ADMIN
    try:
        context = build_rag_context(request.topic, current_user.id)
        system, prompt = build_marketing_prompt(
            request.template_type,
            request.topic,
            context,
            request.additional_context,
        )

        user_message = f"[{request.template_type}] Generate content for: {request.topic}"
        session, user_msg, assistant_msg = await generate_chat_response(
            db,
            current_user.id,
            user_message,
            session_id=request.session_id,
            use_rag=False,
            system_override=system,
            prompt_override=prompt,
        )
        return ChatResponse(
            session_id=session.id,
            message=ChatMessageResponse.model_validate(user_msg),
            assistant_message=ChatMessageResponse.model_validate(assistant_msg),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        detail = sanitize_error_for_user(exc, is_admin)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=detail) from exc
