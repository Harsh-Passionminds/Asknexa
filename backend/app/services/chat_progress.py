from __future__ import annotations

"""AskNexa chat progress reporting helpers."""

import re

from app.core.exceptions import ChatCancelledError
from app.core.progress import progress_tracker

_DOT_LEADER_RE = re.compile(r"\.{2,}\s*\d*\s*$")


async def report(operation_id: str | None, progress: float, message: str) -> None:
    """Report chat progress to the UI."""
    if not operation_id:
        return
    ensure_not_cancelled(operation_id)
    await progress_tracker.update(operation_id, progress, message)


def ensure_not_cancelled(operation_id: str | None) -> None:
    """Raise if the user requested to stop this chat operation."""
    if operation_id and progress_tracker.is_cancelled(operation_id):
        raise ChatCancelledError()


def section_label(title: str) -> str:
    """Clean a section title for display (strip PDF table-of-contents dot leaders)."""
    raw = (title or "").strip() or "Document section"
    cleaned = _DOT_LEADER_RE.sub("", raw).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned or "Document section"


def section_progress_message(index: int, total: int, title: str) -> str:
    """User-visible status while iterating document sections."""
    label = section_label(title)
    if len(label) > 50:
        label = f"{label[:49]}…"
    return f"Reading section {index} of {total}: {label}"
