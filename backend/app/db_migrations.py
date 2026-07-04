from __future__ import annotations

"""Lightweight SQLite migrations for AskNexa schema updates."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


async def run_migrations(engine: AsyncEngine) -> None:
    """Apply idempotent schema migrations."""
    async with engine.begin() as conn:
        result = await conn.execute(text("PRAGMA table_info(documents)"))
        columns = {row[1] for row in result.fetchall()}
        if "section_index" not in columns:
            await conn.execute(text("ALTER TABLE documents ADD COLUMN section_index TEXT"))

        result = await conn.execute(text("PRAGMA table_info(app_settings)"))
        app_columns = {row[1] for row in result.fetchall()}
        if "max_presentation_slides" not in app_columns:
            await conn.execute(
                text("ALTER TABLE app_settings ADD COLUMN max_presentation_slides INTEGER DEFAULT 30")
            )

        result = await conn.execute(text("PRAGMA table_info(chat_messages)"))
        chat_columns = {row[1] for row in result.fetchall()}
        if "presentation_export" not in chat_columns:
            await conn.execute(text("ALTER TABLE chat_messages ADD COLUMN presentation_export TEXT"))

        await _normalize_presentation_chat_messages(conn)


async def _normalize_presentation_chat_messages(conn) -> None:
    """Store readable chat text and export JSON separately for presentation replies."""
    from app.services.presentation_project_parser import normalize_presentation_message_storage

    result = await conn.execute(
        text(
            "SELECT id, content, presentation_export FROM chat_messages "
            "WHERE role = 'assistant' AND ("
            "presentation_export IS NOT NULL "
            "OR instr(content, '```asknexa-presentation') > 0 "
            "OR instr(content, '```json') > 0 "
            "OR instr(content, '\"slides\"') > 0"
            ")"
        )
    )
    rows = result.fetchall()
    for row in rows:
        message_id, content, presentation_export = row[0], row[1] or "", row[2]
        storage = normalize_presentation_message_storage(content, presentation_export)
        if not storage.export_json and storage.display_content == content.strip():
            continue
        await conn.execute(
            text(
                "UPDATE chat_messages SET content = :content, presentation_export = :export "
                "WHERE id = :message_id"
            ),
            {
                "content": storage.display_content,
                "export": storage.export_json,
                "message_id": message_id,
            },
        )
