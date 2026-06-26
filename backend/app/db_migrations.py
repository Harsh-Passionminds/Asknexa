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

