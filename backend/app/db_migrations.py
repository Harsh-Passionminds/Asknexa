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

