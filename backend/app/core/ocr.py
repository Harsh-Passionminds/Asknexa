from __future__ import annotations

"""AskNexa OCR configuration helpers."""

import shutil
from pathlib import Path

from app.config import get_settings

settings = get_settings()


def tesseract_is_available() -> bool:
    """Return True when the Tesseract OCR binary is on PATH or configured explicitly."""
    if settings.ocr_tesseract_cmd:
        return Path(settings.ocr_tesseract_cmd).is_file()
    return shutil.which("tesseract") is not None


def ocr_engine_ready() -> bool:
    """Return True when OCR is enabled and Tesseract is available."""
    return settings.ocr_enabled and tesseract_is_available()


def ocr_unavailable_reason() -> str | None:
    if not settings.ocr_enabled:
        return "Image text extraction is turned off on this server."
    if not tesseract_is_available():
        return (
            "Tesseract OCR is not installed. Install tesseract-ocr on the server "
            "(see DEVELOPER.md) and ensure it is on PATH."
        )
    return None
