from __future__ import annotations

"""Layman-friendly progress updates for AskNexa presentation generation."""

from app.core.progress import progress_tracker


async def report(operation_id: str | None, progress: float, message: str) -> None:
    """Publish a user-visible status line for an in-flight presentation job."""
    if not operation_id:
        return
    await progress_tracker.update(operation_id, progress, message)


def friendly_error(exc: Exception) -> str:
    """Return a safe user-facing error without internal details."""
    message = str(exc).strip()
    if message and not _looks_internal(message):
        return message
    return "We couldn't create your presentation. Please try again."


def _looks_internal(message: str) -> bool:
    lowered = message.lower()
    internal_markers = (
        "traceback",
        "subprocess",
        "piper",
        "python-pptx",
        "pptx",
        "errno",
        "exception",
        "module",
        "sqlite",
    )
    return any(marker in lowered for marker in internal_markers)
