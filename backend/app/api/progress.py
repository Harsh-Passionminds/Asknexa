from __future__ import annotations

"""AskNexa progress tracking API (SSE)."""

import asyncio
import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sse_starlette.sse import EventSourceResponse

from app.core.auth import get_current_user
from app.core.progress import progress_tracker
from app.models.orm import User

router = APIRouter(prefix="/progress", tags=["AskNexa Progress"])


@router.post("/{operation_id}/cancel")
async def cancel_operation(
    operation_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Stop an in-progress AskNexa operation (e.g. chat generation)."""
    if not progress_tracker.cancel(operation_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Operation not found or already finished")
    return {"success": True, "operation_id": operation_id}


@router.get("/{operation_id}/status")
async def get_progress_status(
    operation_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Poll AskNexa operation progress (fallback when SSE parsing fails)."""
    state = progress_tracker.get(operation_id)
    if not state:
        return {"operation_id": operation_id, "progress": 0, "message": "Unknown", "steps": [], "done": True, "success": False, "cancelled": False, "error": "Operation not found"}
    return {
        "operation_id": operation_id,
        "progress": state.progress,
        "message": state.message,
        "steps": list(state.steps),
        "done": state.done,
        "success": state.success,
        "error": state.error,
        "cancelled": state.cancelled,
        "result": state.result,
    }


@router.get("/{operation_id}")
async def stream_progress(
    operation_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Stream progress updates for an AskNexa operation via Server-Sent Events."""

    async def event_generator():
        queue = progress_tracker.subscribe(operation_id)
        if not queue:
            state = progress_tracker.get(operation_id)
            if state:
                yield {
                    "event": "progress",
                    "data": json.dumps({
                        "operation_id": operation_id,
                        "progress": state.progress,
                        "message": state.message,
                        "done": state.done,
                        "success": state.success,
                        "error": state.error,
                    }),
                }
            else:
                yield {"event": "error", "data": json.dumps({"error": "Operation not found"})}
            return

        try:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield {
                        "event": "progress",
                        "data": event.model_dump_json(),
                    }
                    if event.done:
                        break
                except asyncio.TimeoutError:
                    yield {"event": "ping", "data": "{}"}
        finally:
            progress_tracker.cleanup(operation_id)

    return EventSourceResponse(event_generator())
