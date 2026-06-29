from __future__ import annotations

"""AskNexa application-specific exceptions."""


class ChatCancelledError(Exception):
    """Raised when the user stops an in-progress chat generation."""
