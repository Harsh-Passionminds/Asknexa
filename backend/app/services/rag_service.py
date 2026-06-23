from __future__ import annotations

"""AskNexa RAG chat service combining retrieval and LLM generation."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.orm import AppSettings, ChatMessage, ChatSession
from app.services.llm import ollama_service
from app.services.vector_store import search_similar

RAG_SYSTEM_PROMPT = """You are AskNexa, an offline document assistant.

IMPORTANT RULES:
1. Document text is provided below in the "DOCUMENT EXCERPTS" section — you ALREADY have it.
2. NEVER say you cannot access, open, or read files. The content is pasted into this prompt.
3. Answer ONLY using the excerpts below. If the answer is not in the excerpts, say what is missing.
4. Be concise and cite which source number you used when relevant.
5. Use the previous conversation when the user asks follow-up questions (e.g. "tell me more", "what about that")."""

CHAT_SYSTEM_PROMPT = """You are AskNexa, a helpful AI assistant.
Answer the user's questions clearly and concisely."""


async def get_active_model(db: AsyncSession) -> str:
    """Get the currently active LLM model for AskNexa."""
    from app.config import get_settings

    settings = get_settings()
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
) -> str:
    """Retrieve and format relevant context for AskNexa RAG (user-scoped)."""
    chunks = search_similar(query, user_id=user_id, document_ids=document_ids)
    if not chunks:
        return ""

    context_parts = []
    for i, chunk in enumerate(chunks, 1):
        meta = chunk.get("metadata") or {}
        source = meta.get("filename", f"chunk {i}")
        context_parts.append(f"[Source {i} — {source}]\n{chunk['text']}")
    return "\n\n".join(context_parts)


def _format_history(history: list[ChatMessage]) -> str:
    """Format recent chat messages for LLM context."""
    return "\n".join(f"{m.role}: {m.content}" for m in history)


async def generate_chat_response(
    db: AsyncSession,
    user_id: int,
    message: str,
    session_id: int | None = None,
    use_rag: bool = True,
    document_ids: list[int] | None = None,
    system_override: str | None = None,
    prompt_override: str | None = None,
) -> tuple[ChatSession, ChatMessage, ChatMessage]:
    """Generate an AskNexa chat response with optional RAG."""
    session = await get_or_create_session(db, user_id, session_id)

    if session.title == "New Chat" and message:
        session.title = message[:80] + ("..." if len(message) > 80 else "")

    user_msg = ChatMessage(session_id=session.id, role="user", content=message)
    db.add(user_msg)
    await db.flush()

    model = await get_active_model(db)

    if prompt_override:
        system = system_override or CHAT_SYSTEM_PROMPT
        prompt = prompt_override
    elif use_rag:
        context = build_rag_context(message, user_id, document_ids=document_ids)
        system = RAG_SYSTEM_PROMPT
        if context:
            prompt = (
                "=== DOCUMENT EXCERPTS (from uploaded files) ===\n"
                f"{context}\n"
                "=== END DOCUMENT EXCERPTS ===\n\n"
                f"Question: {message}\n\n"
                "Answer the question using the excerpts above."
            )
        else:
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
    else:
        system = CHAT_SYSTEM_PROMPT
        prompt = message

    # Include recent conversation history for context
    history_result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == session.id, ChatMessage.id != user_msg.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(6)
    )
    history = list(reversed(history_result.scalars().all()))

    if history and not prompt_override:
        history_text = _format_history(history)
        prompt = f"Previous conversation:\n{history_text}\n\n{prompt}"

    response_text = await ollama_service.generate(prompt, model=model, system=system)

    assistant_msg = ChatMessage(session_id=session.id, role="assistant", content=response_text)
    db.add(assistant_msg)
    await db.flush()

    return session, user_msg, assistant_msg
