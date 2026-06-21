from __future__ import annotations

"""AskNexa document text extraction for multiple file formats."""

from pathlib import Path

import pandas as pd
from docx import Document as DocxDocument
from pypdf import PdfReader


class DocumentProcessor:
    """Extracts text content from AskNexa-supported document formats."""

    SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".xlsx", ".csv"}

    @classmethod
    def is_supported(cls, filename: str) -> bool:
        return Path(filename).suffix.lower() in cls.SUPPORTED_EXTENSIONS

    @classmethod
    def extract_text(cls, file_path: Path) -> str:
        """Extract plain text from a supported AskNexa document."""
        suffix = file_path.suffix.lower()
        if suffix == ".pdf":
            return cls._extract_pdf(file_path)
        if suffix == ".docx":
            return cls._extract_docx(file_path)
        if suffix == ".txt":
            return cls._extract_txt(file_path)
        if suffix == ".xlsx":
            return cls._extract_xlsx(file_path)
        if suffix == ".csv":
            return cls._extract_csv(file_path)
        raise ValueError(f"Unsupported file type for AskNexa: {suffix}")

    @staticmethod
    def _extract_pdf(file_path: Path) -> str:
        reader = PdfReader(str(file_path))
        pages = []
        for page in reader.pages:
            text = page.extract_text()
            if text:
                pages.append(text)
        return "\n\n".join(pages)

    @staticmethod
    def _extract_docx(file_path: Path) -> str:
        doc = DocxDocument(str(file_path))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        return "\n\n".join(paragraphs)

    @staticmethod
    def _extract_txt(file_path: Path) -> str:
        return file_path.read_text(encoding="utf-8", errors="replace")

    @staticmethod
    def _extract_xlsx(file_path: Path) -> str:
        xl = pd.ExcelFile(file_path)
        parts = []
        for sheet_name in xl.sheet_names:
            df = pd.read_excel(xl, sheet_name=sheet_name)
            parts.append(f"Sheet: {sheet_name}\n{df.to_string(index=False)}")
        return "\n\n".join(parts)

    @staticmethod
    def _extract_csv(file_path: Path) -> str:
        df = pd.read_csv(file_path)
        return df.to_string(index=False)
