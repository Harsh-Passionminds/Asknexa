from __future__ import annotations

"""Structure-aware text extraction for AskNexa document preprocessing."""

import re
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader


@dataclass
class DocumentBlock:
    """A text block with section context."""

    text: str
    section_title: str
    heading_level: int = 0
    page_number: int | None = None
    source: str = "text"


@dataclass
class StructuredDocument:
    """Parsed document with section blocks."""

    blocks: list[DocumentBlock] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    ocr_stats: object | None = None


_HEADING_RE = re.compile(r"^(#{1,6}\s+|[0-9]+(?:\.[0-9]+)*[\.\)]\s+)(.+)$")
_SERIES_RE = re.compile(r"\b([A-Z][A-Za-z0-9]*(?:\s+[A-Z][A-Za-z0-9]*)*)\s+Series\b")
_ALLCAPS_HEADING_RE = re.compile(r"^[A-Z0-9][A-Z0-9\s/&\-]{3,80}$")


def _is_probable_heading(line: str) -> bool:
    stripped = line.strip()
    if not stripped or len(stripped) > 120:
        return False
    if _HEADING_RE.match(stripped):
        return True
    if stripped.endswith(":") and len(stripped) < 80:
        return True
    if _ALLCAPS_HEADING_RE.match(stripped) and len(stripped.split()) <= 10:
        return True
    words = stripped.split()
    if len(words) <= 8 and stripped[0].isupper() and not stripped.endswith("."):
        if sum(1 for w in words if w[:1].isupper()) >= max(1, len(words) - 1):
            return True
    return False


def _heading_level(line: str) -> int:
    stripped = line.strip()
    md = re.match(r"^(#{1,6})\s+", stripped)
    if md:
        return len(md.group(1))
    if _ALLCAPS_HEADING_RE.match(stripped):
        return 1
    numbered = re.match(r"^([0-9]+(?:\.[0-9]+)*)", stripped)
    if numbered:
        return min(3, numbered.group(1).count(".") + 1)
    return 2


def _clean_heading(line: str) -> str:
    stripped = line.strip()
    stripped = re.sub(r"^#{1,6}\s+", "", stripped)
    stripped = re.sub(r"^[0-9]+(?:\.[0-9]+)*[\.\)]\s+", "", stripped)
    return stripped.rstrip(":").strip()


def _parse_plain_lines(lines: list[str], page_number: int | None = None) -> list[DocumentBlock]:
    blocks: list[DocumentBlock] = []
    current_section = "Introduction"
    paragraph_lines: list[str] = []

    def flush_paragraph() -> None:
        nonlocal paragraph_lines
        if not paragraph_lines:
            return
        text = " ".join(paragraph_lines).strip()
        if text:
            blocks.append(
                DocumentBlock(
                    text=text,
                    section_title=current_section,
                    heading_level=0,
                    page_number=page_number,
                )
            )
        paragraph_lines = []

    for raw in lines:
        line = raw.strip()
        if not line:
            flush_paragraph()
            continue
        if _is_probable_heading(line):
            flush_paragraph()
            current_section = _clean_heading(line) or current_section
            blocks.append(
                DocumentBlock(
                    text=current_section,
                    section_title=current_section,
                    heading_level=_heading_level(line),
                    page_number=page_number,
                )
            )
            continue
        paragraph_lines.append(line)

    flush_paragraph()
    return blocks


def extract_keywords(text: str) -> list[str]:
    """Extract product-like keywords for hybrid retrieval."""
    found: list[str] = []
    for match in _SERIES_RE.finditer(text):
        phrase = match.group(0).strip()
        if phrase not in found:
            found.append(phrase)
    for line in text.splitlines():
        stripped = line.strip()
        if _is_probable_heading(stripped):
            title = _clean_heading(stripped)
            if title and title not in found and len(title) < 80:
                found.append(title)
    return found[:50]


class StructuredDocumentExtractor:
    """Extract section-aware blocks from supported AskNexa documents."""

    @classmethod
    def extract(cls, file_path: Path) -> StructuredDocument:
        suffix = file_path.suffix.lower()
        if suffix == ".docx":
            blocks = cls._extract_docx(file_path)
        elif suffix == ".pdf":
            blocks = cls._extract_pdf(file_path)
        elif suffix in {".xlsx", ".csv", ".txt"}:
            from app.services.document_processor import DocumentProcessor

            text = DocumentProcessor.extract_text(file_path)
            blocks = _parse_plain_lines(text.splitlines()) if text.strip() else []
        else:
            text = file_path.read_text(encoding="utf-8", errors="replace")
            blocks = _parse_plain_lines(text.splitlines())

        if not blocks:
            from app.services.document_processor import DocumentProcessor

            text = DocumentProcessor.extract_text(file_path)
            if text.strip():
                blocks = _parse_plain_lines(text.splitlines())

        full_text = "\n".join(b.text for b in blocks)
        return StructuredDocument(blocks=blocks, keywords=extract_keywords(full_text))

    @staticmethod
    def _extract_docx(file_path: Path) -> list[DocumentBlock]:
        doc = DocxDocument(str(file_path))
        blocks: list[DocumentBlock] = []
        current_section = "Introduction"

        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue

            style_name = (para.style.name if para.style else "") or ""
            is_heading = style_name.startswith("Heading")
            if is_heading:
                try:
                    level = int(style_name.split()[-1])
                except ValueError:
                    level = 1
                current_section = text
                blocks.append(
                    DocumentBlock(
                        text=text,
                        section_title=current_section,
                        heading_level=level,
                    )
                )
                continue

            blocks.append(
                DocumentBlock(
                    text=text,
                    section_title=current_section,
                    heading_level=0,
                )
            )

        return blocks

    @staticmethod
    def _extract_pdf(file_path: Path) -> list[DocumentBlock]:
        reader = PdfReader(str(file_path))
        blocks: list[DocumentBlock] = []
        for page_num, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            if not text.strip():
                continue
            blocks.extend(_parse_plain_lines(text.splitlines(), page_number=page_num))
        return blocks
