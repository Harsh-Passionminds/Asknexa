from __future__ import annotations

"""AskNexa chat and session API routes."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.auth import get_current_user, sanitize_error_for_user
from app.core.exceptions import ChatCancelledError
from app.core.documents import validate_owned_document_ids
from app.core.progress import progress_tracker
from app.database import AsyncSessionLocal, get_db
from app.models.orm import ChatMessage, ChatSession, User, UserRole
from app.schemas import (
    ChatMessageResponse,
    ChatRequest,
    ChatResponse,
    ChatSendResponse,
    ChatSessionResponse,
    MarketingTemplateRequest,
)
from app.services.chat_messages import serialize_chat_message
from app.services.chat_progress import report
from app.services.marketing_templates import build_marketing_prompt, get_template_list
from app.services.rag_service import build_rag_context, generate_chat_response

router = APIRouter(prefix="/chat", tags=["AskNexa Chat"])


async def _run_chat_background(
    operation_id: str,
    user_id: int,
    request: ChatRequest,
    is_admin: bool,
) -> None:
    """Generate a chat reply in the background with user-visible progress."""
    async with AsyncSessionLocal() as db:
        try:
            await report(operation_id, 5, "Reading your question…")

            document_ids: list[int] | None = None
            if request.use_rag and request.document_ids:
                document_ids = await validate_owned_document_ids(db, user_id, request.document_ids)

            session, user_msg, assistant_msg, synthesis_mode, coverage_report = await generate_chat_response(
                db,
                user_id,
                request.message,
                session_id=request.session_id,
                use_rag=request.use_rag,
                document_ids=document_ids,
                include_suggested_content=request.include_suggested_content,
                show_sources=request.show_sources,
                operation_id=operation_id,
            )
            await db.commit()

            result = {
                "session_id": session.id,
                "message": serialize_chat_message(user_msg).model_dump(mode="json"),
                "assistant_message": serialize_chat_message(assistant_msg).model_dump(mode="json"),
                "synthesis_mode": synthesis_mode,
                "coverage_report": coverage_report,
            }
            await progress_tracker.update(
                operation_id,
                100,
                "Your answer is ready",
                done=True,
                success=True,
                result=result,
            )
        except ChatCancelledError:
            await db.rollback()
            await progress_tracker.update(
                operation_id,
                100,
                "Response stopped",
                done=True,
                success=False,
                cancelled=True,
                error="Response generation stopped.",
            )
        except Exception as exc:
            await db.rollback()
            detail = sanitize_error_for_user(exc, is_admin)
            await progress_tracker.update(
                operation_id,
                100,
                "Could not complete your request",
                done=True,
                success=False,
                error=detail,
            )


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
    return [serialize_chat_message(message) for message in msg_result.scalars().all()]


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


@router.post("/send", response_model=ChatSendResponse)
async def send_message(
    request: ChatRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Start chat generation; poll /api/progress/{operation_id}/status for updates."""
    is_admin = current_user.role == UserRole.ADMIN
    if request.use_rag and request.document_ids:
        await validate_owned_document_ids(db, current_user.id, request.document_ids)

    operation_id = progress_tracker.create_operation()
    asyncio.create_task(_run_chat_background(operation_id, current_user.id, request, is_admin))
    return ChatSendResponse(operation_id=operation_id)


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
        session, user_msg, assistant_msg, synthesis_mode, coverage_report = await generate_chat_response(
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
            message=serialize_chat_message(user_msg),
            assistant_message=serialize_chat_message(assistant_msg),
            synthesis_mode=synthesis_mode,
            coverage_report=coverage_report,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        detail = sanitize_error_for_user(exc, is_admin)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=detail) from exc
