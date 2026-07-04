from __future__ import annotations

"""Serialize AskNexa chat messages for API responses."""

import json

from app.models.orm import ChatMessage
from app.schemas import ChatMessageResponse
from app.services.presentation_project_parser import split_stored_presentation_message


def serialize_chat_message(message: ChatMessage) -> ChatMessageResponse:
    """Return display content and optional presentation export for the UI."""
    storage = split_stored_presentation_message(
        message.content,
        message.presentation_export,
    )
    export_dict = None
    if storage.export_json:
        try:
            parsed = json.loads(storage.export_json)
            if isinstance(parsed, dict):
                export_dict = parsed
        except json.JSONDecodeError:
            export_dict = None

    return ChatMessageResponse(
        id=message.id,
        role=message.role,
        content=storage.display_content,
        presentation_export=export_dict,
        created_at=message.created_at,
    )
