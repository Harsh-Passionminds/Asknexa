from __future__ import annotations

"""AskNexa presentation builder paths and job metadata."""

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.config import get_settings

settings = get_settings()

PROJECT_FILE_EXTENSION = ".asknexa-project.json"
MAX_OUTPUT_FILENAME_LEN = 128


def sanitize_output_filename(value: str, *, default: str = "presentation.pptx") -> str:
    """Return a safe .pptx download filename."""
    cleaned = (value or "").strip()
    if not cleaned:
        return default
    cleaned = cleaned.replace("\\", "/").split("/")[-1]
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", cleaned)
    if not cleaned.lower().endswith(".pptx"):
        cleaned = f"{cleaned}.pptx"
    stem = cleaned[:-5]
    stem = re.sub(r"[^\w\s.\-()]", "", stem, flags=re.UNICODE).strip(" .")
    stem = re.sub(r"\s+", " ", stem)
    if not stem:
        return default
    if len(stem) > MAX_OUTPUT_FILENAME_LEN - 5:
        stem = stem[: MAX_OUTPUT_FILENAME_LEN - 5].rstrip(" .")
    return f"{stem}.pptx"


def user_presentation_dir(user_id: int) -> Path:
    return settings.presentation_dir / f"user_{user_id}"


def user_templates_dir(user_id: int) -> Path:
    return user_presentation_dir(user_id) / "templates"


def template_path(user_id: int, template_id: str) -> Path:
    return user_templates_dir(user_id) / f"{template_id}.pptx"


def create_template_id() -> str:
    return str(uuid.uuid4())


def create_job_id() -> str:
    return str(uuid.uuid4())


def job_dir(user_id: int, job_id: str) -> Path:
    return user_presentation_dir(user_id) / "jobs" / job_id


def job_output_path(user_id: int, job_id: str) -> Path:
    return job_dir(user_id, job_id) / "presentation.pptx"


def job_meta_path(user_id: int, job_id: str) -> Path:
    return job_dir(user_id, job_id) / "meta.json"


def write_job_meta(
    user_id: int,
    job_id: str,
    *,
    slide_count: int,
    filename: str,
    used_template: bool,
    slides_with_narration: int = 0,
    audio_files: list[str] | None = None,
) -> None:
    directory = job_dir(user_id, job_id)
    directory.mkdir(parents=True, exist_ok=True)
    meta = {
        "job_id": job_id,
        "user_id": user_id,
        "slide_count": slide_count,
        "slides_with_narration": slides_with_narration,
        "audio_files": audio_files or [],
        "filename": filename,
        "used_template": used_template,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    job_meta_path(user_id, job_id).write_text(json.dumps(meta, indent=2), encoding="utf-8")


def read_job_meta(user_id: int, job_id: str) -> dict | None:
    path = job_meta_path(user_id, job_id)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
