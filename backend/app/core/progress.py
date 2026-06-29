from __future__ import annotations

"""AskNexa progress tracking for long-running UI operations."""

import asyncio
import re
import uuid
from dataclasses import dataclass, field

from app.schemas import ProgressEvent

# Section-by-section updates are transient — keep only the latest in the UI.
_TRANSIENT_STEP_PREFIXES = (
    "Reading section ",
    "Reading:",
)


def _is_transient_step(message: str) -> bool:
    return any(message.startswith(prefix) for prefix in _TRANSIENT_STEP_PREFIXES)


@dataclass
class OperationState:
    """Tracks progress of an AskNexa background operation."""

    operation_id: str
    progress: float = 0.0
    message: str = "Starting..."
    steps: list[str] = field(default_factory=list)
    done: bool = False
    success: bool | None = None
    error: str | None = None
    cancelled: bool = False
    result: dict | None = None
    subscribers: list[asyncio.Queue] = field(default_factory=list)


class ProgressTracker:
    """In-memory progress tracker for AskNexa UI operations."""

    def __init__(self) -> None:
        self._operations: dict[str, OperationState] = {}

    def create_operation(self) -> str:
        """Create a new AskNexa operation and return its ID."""
        operation_id = str(uuid.uuid4())
        self._operations[operation_id] = OperationState(operation_id=operation_id)
        return operation_id

    def get(self, operation_id: str) -> OperationState | None:
        return self._operations.get(operation_id)

    def is_cancelled(self, operation_id: str) -> bool:
        state = self._operations.get(operation_id)
        return bool(state and state.cancelled)

    def cancel(self, operation_id: str) -> bool:
        """Mark an in-progress operation as cancelled. Returns False if not found or already done."""
        state = self._operations.get(operation_id)
        if not state or state.done:
            return False
        state.cancelled = True
        return True

    async def update(
        self,
        operation_id: str,
        progress: float,
        message: str,
        done: bool = False,
        success: bool | None = None,
        error: str | None = None,
        cancelled: bool = False,
        result: dict | None = None,
    ) -> None:
        """Update progress and notify all subscribers."""
        state = self._operations.get(operation_id)
        if not state:
            return

        if state.message and state.message != message:
            if not _is_transient_step(state.message) and state.message not in state.steps:
                state.steps.append(state.message)

        state.progress = min(max(progress, 0.0), 100.0)
        state.message = message
        state.done = done
        state.success = success
        state.error = error
        if cancelled:
            state.cancelled = True
        if result is not None:
            state.result = result

        if done and message and message not in state.steps and not _is_transient_step(message):
            state.steps.append(message)

        event = ProgressEvent(
            operation_id=operation_id,
            progress=state.progress,
            message=state.message,
            steps=list(state.steps),
            done=state.done,
            success=state.success,
            error=state.error,
            cancelled=state.cancelled,
            result=state.result,
        )
        for queue in state.subscribers:
            await queue.put(event)

    def subscribe(self, operation_id: str) -> asyncio.Queue | None:
        """Subscribe to progress updates for an AskNexa operation."""
        state = self._operations.get(operation_id)
        if not state:
            return None
        queue: asyncio.Queue = asyncio.Queue()
        state.subscribers.append(queue)
        return queue

    def cleanup(self, operation_id: str) -> None:
        """Remove completed AskNexa operation from memory."""
        self._operations.pop(operation_id, None)


progress_tracker = ProgressTracker()
