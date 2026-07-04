from __future__ import annotations

"""AskNexa RAG chat service combining retrieval and LLM generation."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.models.orm import AppSettings, ChatMessage, ChatSession
from app.services.llm import ollama_service
from app.services.retrieval import (
    is_presentation_deck_request,
    is_synthesis_request,
    load_document_keywords,
    retrieve_for_qa,
)
from app.services.chat_progress import ensure_not_cancelled, report
from app.services.synthesis import QA_GROUNDED_SYSTEM, build_qa_prompt, run_synthesis_pipeline

settings = get_settings()

CHAT_SYSTEM_PROMPT = """You are AskNexa, a helpful AI assistant.
Answer the user's questions clearly and concisely."""


async def get_active_model(db: AsyncSession) -> str:
    """Get the currently active LLM model for AskNexa."""
    result = await db.execute(select(AppSettings).where(AppSettings.id == 1))
    app_settings = result.scalar_one_or_none()
    if app_settings:
        return app_settings.active_llm_model
    return settings.default_llm_model


async def get_or_create_session(
    db: AsyncSession,
    user_id: int,
    session_id: int | None = None,
    title: str | None = None,
) -> ChatSession:
    """Get existing or create new AskNexa chat session."""
    if session_id:
        result = await db.execute(
            select(ChatSession)
            .where(ChatSession.id == session_id, ChatSession.user_id == user_id)
            .options(selectinload(ChatSession.messages))
        )
        session = result.scalar_one_or_none()
        if session:
            return session

    session = ChatSession(user_id=user_id, title=title or "New Chat")
    db.add(session)
    await db.flush()
    return session


def build_rag_context(
    query: str,
    user_id: int,
    document_ids: list[int] | None = None,
    document_keywords: list[str] | None = None,
) -> str:
    """Retrieve and format relevant context for AskNexa RAG (user-scoped)."""
    chunks = retrieve_for_qa(query, user_id, document_ids, document_keywords)
    if not chunks:
        return ""

    context_parts = []
    for i, chunk in enumerate(chunks, 1):
        meta = chunk.get("metadata") or {}
        source = meta.get("filename", f"chunk {i}")
        section = meta.get("section_title", "")
        label = f"{source} — {section}" if section else source
        context_parts.append(f"[Source {i} — {label}]\n{chunk['text']}")
    return "\n\n".join(context_parts)


def _format_history(history: list[ChatMessage]) -> str:
    return "\n".join(f"{m.role}: {m.content}" for m in history)


async def generate_chat_response(
    db: AsyncSession,
    user_id: int,
    message: str,
    session_id: int | None = None,
    use_rag: bool = True,
    document_ids: list[int] | None = None,
    include_suggested_content: bool = True,
    show_sources: bool = True,
    system_override: str | None = None,
    prompt_override: str | None = None,
    operation_id: str | None = None,
) -> tuple[ChatSession, ChatMessage, ChatMessage, str | None, list[str] | None]:
    """Generate an AskNexa chat response with optional RAG or synthesis pipeline."""
    ensure_not_cancelled(operation_id)
    session = await get_or_create_session(db, user_id, session_id)

    if session.title == "New Chat" and message:
        session.title = message[:80] + ("..." if len(message) > 80 else "")

    user_msg = ChatMessage(session_id=session.id, role="user", content=message)
    db.add(user_msg)
    await db.flush()

    model = await get_active_model(db)
    synthesis_mode: str | None = None
    coverage_report: list[str] | None = None
    presentation_export: str | None = None

    history_result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == session.id, ChatMessage.id != user_msg.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(6)
    )
    history = list(reversed(history_result.scalars().all()))
    history_text = _format_history(history) if history else None

    # Release the SQLite write lock before long-running LLM work.
    await db.commit()
    ensure_not_cancelled(operation_id)

    if prompt_override:
        system = system_override or CHAT_SYSTEM_PROMPT
        prompt = prompt_override
        if history_text:
            prompt = f"Previous conversation:\n{history_text}\n\n{prompt}"
        await report(operation_id, 70, "Writing your answer…")
        response_text = await ollama_service.generate(
            prompt, model=model, system=system, operation_id=operation_id
        )
    elif use_rag and is_presentation_deck_request(message):
        synthesis_mode = "presentation"
        effective_doc_ids = document_ids
        if not effective_doc_ids:
            from sqlalchemy import select as sql_select
            from app.models.orm import Document

            result = await db.execute(
                sql_select(Document.id).where(
                    Document.uploaded_by == user_id,
                    Document.status == "indexed",
                )
            )
            effective_doc_ids = [row[0] for row in result.all()]

        if not effective_doc_ids:
            response_text = (
                "No indexed documents are available. Upload documents in the Documents tab "
                "and select them for chat before requesting a slide deck."
            )
        else:
            await report(operation_id, 12, "Building a slide deck from your documents…")
            response_text, coverage_report, presentation_export = await run_synthesis_pipeline(
                db,
                user_id,
                message,
                effective_doc_ids,
                model,
                include_suggested=False,
                show_sources=False,
                operation_id=operation_id,
                output_mode="presentation",
            )
    elif use_rag and is_synthesis_request(message):
        synthesis_mode = "synthesis"
        effective_doc_ids = document_ids
        if not effective_doc_ids:
            from sqlalchemy import select as sql_select
            from app.models.orm import Document

            result = await db.execute(
                sql_select(Document.id).where(
                    Document.uploaded_by == user_id,
                    Document.status == "indexed",
                )
            )
            effective_doc_ids = [row[0] for row in result.all()]

        if not effective_doc_ids:
            response_text = (
                "No indexed documents are available. Upload documents in the Documents tab "
                "and select them for chat before requesting presentations or brochures."
            )
        else:
            await report(operation_id, 12, "Preparing a detailed answer from your documents…")
            response_text, coverage_report, _ = await run_synthesis_pipeline(
                db,
                user_id,
                message,
                effective_doc_ids,
                model,
                include_suggested=include_suggested_content,
                show_sources=show_sources,
                operation_id=operation_id,
            )
    elif use_rag:
        await report(operation_id, 25, "Searching your uploaded documents…")
        keywords = []
        if document_ids:
            keywords = await load_document_keywords(db, document_ids, user_id)

        context = build_rag_context(message, user_id, document_ids=document_ids, document_keywords=keywords)
        system = QA_GROUNDED_SYSTEM
        if context:
            await report(operation_id, 55, "Found relevant information in your documents")
            prompt = build_qa_prompt(message, context, history_text)
        else:
            await report(operation_id, 45, "Looking through your document library…")
            from app.services.vector_store import get_indexed_chunk_count

            indexed = get_indexed_chunk_count(user_id, document_ids)
            if indexed > 0:
                scope = "the selected documents" if document_ids else "your uploaded documents"
                prompt = (
                    f"Documents are indexed ({indexed} chunks) but no close match was found in {scope}.\n"
                    f"Question: {message}\n\n"
                    "Tell the user to rephrase, or ask about topics likely in their uploaded documents."
                )
            else:
                if document_ids:
                    prompt = (
                        "The selected documents are not indexed or contain no searchable text.\n"
                        f"Question: {message}\n\n"
                        "Tell the user to select different documents or re-upload them."
                    )
                else:
                    prompt = (
                        "No documents have been uploaded yet.\n"
                        f"Question: {message}\n\n"
                        "Tell the user to upload documents in the Documents tab first."
                    )
            if history_text:
                prompt = f"Previous conversation:\n{history_text}\n\n{prompt}"

        await report(operation_id, 80, "Writing your answer…")
        response_text = await ollama_service.generate(
            prompt,
            model=model,
            system=system,
            temperature=settings.rag_qa_temperature,
            operation_id=operation_id,
        )
    else:
        await report(operation_id, 40, "Thinking about your question…")
        system = CHAT_SYSTEM_PROMPT
        prompt = message
        if history_text:
            prompt = f"Previous conversation:\n{history_text}\n\n{prompt}"
        await report(operation_id, 80, "Writing your answer…")
        response_text = await ollama_service.generate(
            prompt, model=model, system=system, operation_id=operation_id
        )

    assistant_msg = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=response_text,
        presentation_export=presentation_export,
    )
    if presentation_export or synthesis_mode == "presentation":
        from app.services.presentation_project_parser import normalize_presentation_message_storage

        storage = normalize_presentation_message_storage(
            assistant_msg.content,
            assistant_msg.presentation_export,
        )
        assistant_msg.content = storage.display_content
        assistant_msg.presentation_export = storage.export_json
    db.add(assistant_msg)
    await db.flush()

    return session, user_msg, assistant_msg, synthesis_mode, coverage_report
