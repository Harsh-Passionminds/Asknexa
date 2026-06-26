from __future__ import annotations

"""AskNexa progress tracking for long-running UI operations."""

import asyncio
import uuid
from dataclasses import dataclass, field

from app.schemas import ProgressEvent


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

    async def update(
        self,
        operation_id: str,
        progress: float,
        message: str,
        done: bool = False,
        success: bool | None = None,
        error: str | None = None,
        result: dict | None = None,
    ) -> None:
        """Update progress and notify all subscribers."""
        state = self._operations.get(operation_id)
        if not state:
            return

        if state.message and state.message != message and state.message not in state.steps:
            state.steps.append(state.message)

        state.progress = min(max(progress, 0.0), 100.0)
        state.message = message
        state.done = done
        state.success = success
        state.error = error
        if result is not None:
            state.result = result

        if done and message and message not in state.steps:
            state.steps.append(message)

        event = ProgressEvent(
            operation_id=operation_id,
            progress=state.progress,
            message=state.message,
            steps=list(state.steps),
            done=state.done,
            success=state.success,
            error=state.error,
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
