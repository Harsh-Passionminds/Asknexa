from __future__ import annotations

"""Layman-friendly progress updates for AskNexa chat generation."""

from app.core.progress import progress_tracker


async def report(operation_id: str | None, progress: float, message: str) -> None:
    """Publish a user-visible status line for an in-flight chat operation."""
    if not operation_id:
        return
    await progress_tracker.update(operation_id, progress, message)


def section_label(title: str, max_len: int = 48) -> str:
    """Shorten long section names for status messages."""
    clean = " ".join(title.split())
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rstrip() + "…"
