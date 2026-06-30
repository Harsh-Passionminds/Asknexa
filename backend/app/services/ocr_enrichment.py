from __future__ import annotations

"""Attach OCR text blocks from document images during ingest."""

from pathlib import Path

from docx import Document as DocxDocument
from docx.oxml.ns import qn
from pypdf import PdfReader

from app.config import get_settings
from app.core.ocr import ocr_engine_ready
from app.core.progress import progress_tracker
from app.services.ocr_service import (
    OcrStats,
    is_duplicate_of_existing,
    ocr_image_bytes,
)
from app.services.structured_document import DocumentBlock, StructuredDocument

settings = get_settings()

_DRAWING_BLIP_XPATH = ".//a:blip"


def _existing_document_text(structured: StructuredDocument) -> str:
    return "\n\n".join(block.text for block in structured.blocks if block.text)


def _iter_docx_images(file_path: Path) -> list[tuple[str, bytes, str]]:
    """Yield (section_title, image_bytes, label) in document order."""
    found: list[tuple[str, bytes, str]] = []
    try:
        found = _iter_docx_inline_images(file_path)
    except Exception:
        found = []

    if found:
        return found

    return _iter_docx_media_zip(file_path)


def _iter_docx_inline_images(file_path: Path) -> list[tuple[str, bytes, str]]:
    doc = DocxDocument(str(file_path))
    current_section = "Introduction"
    found: list[tuple[str, bytes, str]] = []
    seen_embeds: set[str] = set()

    for index, para in enumerate(doc.paragraphs, start=1):
        text = para.text.strip()
        style_name = (para.style.name if para.style else "") or ""
        if text and style_name.startswith("Heading"):
            current_section = text

        for run in para.runs:
            # python-docx xpath() registers OOXML namespaces internally; do not pass namespaces=
            blips = run._element.xpath(_DRAWING_BLIP_XPATH)
            for blip in blips:
                embed = blip.get(qn("r:embed"))
                if not embed or embed in seen_embeds:
                    continue
                part = doc.part.related_parts.get(embed)
                if not part or not getattr(part, "blob", None):
                    continue
                seen_embeds.add(embed)
                label = getattr(part, "partname", f"image_{index}")
                found.append((current_section, part.blob, str(label)))

    return found


def _iter_docx_media_zip(file_path: Path) -> list[tuple[str, bytes, str]]:
    """Fallback: read images from word/media/ when inline OOXML walk fails."""
    import zipfile

    found: list[tuple[str, bytes, str]] = []
    with zipfile.ZipFile(file_path) as archive:
        for name in sorted(archive.namelist()):
            if not name.startswith("word/media/"):
                continue
            suffix = Path(name).suffix.lower()
            if suffix not in {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp"}:
                continue
            found.append(("Image content", archive.read(name), name))
    return found


def _iter_pdf_images(file_path: Path) -> list[tuple[str, bytes, str]]:
    reader = PdfReader(str(file_path))
    found: list[tuple[str, bytes, str]] = []
    for page_num, page in enumerate(reader.pages, start=1):
        images = getattr(page, "images", None)
        if not images:
            continue
        for name, image in images.items():
            data = getattr(image, "data", None)
            if data:
                found.append((f"Page {page_num}", data, f"page_{page_num}_{name}"))
    return found


async def enrich_structured_document_with_ocr(
    structured: StructuredDocument,
    file_path: Path,
    operation_id: str | None = None,
) -> StructuredDocument:
    """Add high-confidence OCR text blocks from images in DOCX/PDF files."""
    stats = OcrStats(enabled=ocr_engine_ready())
    structured.ocr_stats = stats

    if not stats.enabled:
        return structured

    suffix = file_path.suffix.lower()
    if suffix == ".docx":
        candidates = _iter_docx_images(file_path)
    elif suffix == ".pdf":
        candidates = _iter_pdf_images(file_path)
    else:
        return structured

    stats.images_found = len(candidates)
    if not candidates:
        return structured

    if len(candidates) > settings.ocr_max_images_per_document:
        overflow = len(candidates) - settings.ocr_max_images_per_document
        candidates = candidates[: settings.ocr_max_images_per_document]
        stats.images_skipped += overflow
        stats.skip_reasons["max_images_limit"] = (
            stats.skip_reasons.get("max_images_limit", 0) + overflow
        )

    existing_text = _existing_document_text(structured)
    total = len(candidates)

    for index, (section_title, image_bytes, label) in enumerate(candidates, start=1):
        if operation_id:
            await progress_tracker.update(
                operation_id,
                15 + (index / max(total, 1)) * 20,
                f"Reading text from images ({index} of {total})...",
            )

        result = ocr_image_bytes(image_bytes)
        if not result.accepted:
            stats.record_skip(result.reason or "rejected")
            continue

        if is_duplicate_of_existing(result.text, existing_text):
            stats.record_skip("duplicate_text")
            continue

        block_text = f"[Text from image — {label}]\n{result.text}"
        structured.blocks.append(
            DocumentBlock(
                text=block_text,
                section_title=f"{section_title} (image text)",
                heading_level=0,
                source="image_ocr",
            )
        )
        existing_text = f"{existing_text}\n\n{result.text}"
        stats.images_indexed += 1

    return structured
