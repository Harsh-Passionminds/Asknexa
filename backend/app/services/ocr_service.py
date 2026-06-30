from __future__ import annotations

"""AskNexa OCR for image text extraction at document ingest time."""

import re
from dataclasses import dataclass, field
from io import BytesIO

from PIL import Image

from app.config import get_settings
from app.core.ocr import ocr_engine_ready, tesseract_is_available

settings = get_settings()

_WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'’\-_/]*")


@dataclass
class OcrImageResult:
    accepted: bool
    text: str = ""
    mean_confidence: float = 0.0
    reason: str = ""


@dataclass
class OcrStats:
    enabled: bool = False
    images_found: int = 0
    images_indexed: int = 0
    images_skipped: int = 0
    skip_reasons: dict[str, int] = field(default_factory=dict)

    def record_skip(self, reason: str) -> None:
        self.images_skipped += 1
        self.skip_reasons[reason] = self.skip_reasons.get(reason, 0) + 1

    def to_dict(self) -> dict:
        return {
            "enabled": self.enabled,
            "images_found": self.images_found,
            "images_indexed": self.images_indexed,
            "images_skipped": self.images_skipped,
            "skip_reasons": dict(self.skip_reasons),
        }


def _configure_tesseract() -> None:
    import pytesseract

    if settings.ocr_tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = str(settings.ocr_tesseract_cmd)


def _word_quality_ratio(text: str) -> float:
    tokens = text.split()
    if not tokens:
        return 0.0
    good = sum(1 for token in tokens if _WORD_RE.fullmatch(token))
    return good / len(tokens)


def _normalize_ocr_text(text: str) -> str:
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def ocr_image_bytes(image_bytes: bytes) -> OcrImageResult:
    """Run OCR on one image and apply confidence / quality gates."""
    if not ocr_engine_ready():
        return OcrImageResult(accepted=False, reason="ocr_disabled")

    try:
        image = Image.open(BytesIO(image_bytes))
        image.load()
    except Exception:
        return OcrImageResult(accepted=False, reason="unreadable_image")

    width, height = image.size
    if width < settings.ocr_skip_small_images_px or height < settings.ocr_skip_small_images_px:
        return OcrImageResult(accepted=False, reason="too_small")

    if image.mode not in ("RGB", "L"):
        image = image.convert("RGB")

    try:
        import pytesseract
        from pytesseract import Output

        _configure_tesseract()
        data = pytesseract.image_to_data(
            image,
            lang=settings.ocr_languages,
            output_type=Output.DICT,
        )
    except Exception:
        return OcrImageResult(accepted=False, reason="ocr_failed")

    words: list[str] = []
    confidences: list[float] = []
    for word, conf_raw in zip(data.get("text", []), data.get("conf", [])):
        word = (word or "").strip()
        if not word:
            continue
        try:
            conf = float(conf_raw)
        except (TypeError, ValueError):
            continue
        if conf < 0:
            continue
        if conf < settings.ocr_min_word_confidence:
            continue
        words.append(word)
        confidences.append(conf)

    text = _normalize_ocr_text(" ".join(words))
    if len(text) < settings.ocr_min_chars:
        return OcrImageResult(accepted=False, reason="too_short")

    mean_confidence = sum(confidences) / len(confidences) if confidences else 0.0
    if mean_confidence < settings.ocr_min_mean_confidence:
        return OcrImageResult(accepted=False, reason="low_confidence", mean_confidence=mean_confidence)

    if _word_quality_ratio(text) < settings.ocr_min_word_quality_ratio:
        return OcrImageResult(accepted=False, reason="low_word_quality", mean_confidence=mean_confidence)

    return OcrImageResult(accepted=True, text=text, mean_confidence=mean_confidence)


def is_duplicate_of_existing(text: str, existing_text: str) -> bool:
    """Skip OCR text that largely repeats paragraph text already in the document."""
    if not text or not existing_text:
        return False
    needle = re.sub(r"\s+", " ", text.lower()).strip()
    haystack = re.sub(r"\s+", " ", existing_text.lower()).strip()
    if len(needle) < 20:
        return needle in haystack
    if needle in haystack:
        return True
    # Substantial overlap: first 120 chars already present
    return needle[:120] in haystack
