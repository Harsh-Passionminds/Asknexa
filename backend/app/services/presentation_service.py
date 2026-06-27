from __future__ import annotations

"""AskNexa presentation builder — template slides, optional narration, and export."""

import asyncio
import re
import shutil
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pptx import Presentation
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.presentations import (
    create_job_id,
    job_dir,
    job_output_path,
    read_job_meta,
    template_path,
    write_job_meta,
)
from app.core.progress import progress_tracker
from app.core.tts import get_voice, narration_unavailable_reason, normalize_text, tts_engine_ready
from app.models.orm import AppSettings
from app.services.presentation_progress import friendly_error, report
from app.services.presentation_template import (
    PresentationError,
    TemplateValidationResult,
    apply_slide_text,
    clear_slides,
    create_black_presentation,
    embed_slide_audio,
    find_title_content_layout,
    set_black_background,
    validate_template_file,
)
from app.services.tts_service import TtsError, synthesize_to_file, validate_synthesis_request

settings = get_settings()


@dataclass(frozen=True)
class SlideInput:
    title: str
    body: str
    narrator_text: str


async def get_max_presentation_slides(db: AsyncSession) -> int:
    result = await db.execute(select(AppSettings).where(AppSettings.id == 1))
    app_settings = result.scalar_one_or_none()
    if app_settings and app_settings.max_presentation_slides:
        return app_settings.max_presentation_slides
    return settings.presentation_default_max_slides


def get_public_config(*, max_slides: int) -> dict:
    return {
        "enabled": settings.presentation_enabled,
        "max_slides": max_slides,
        "max_title_chars": settings.presentation_max_title_chars,
        "max_body_chars": settings.presentation_max_body_chars,
        "max_narrator_chars": settings.tts_max_chars,
        "max_template_mb": settings.presentation_max_template_mb,
        "tts_ready": tts_engine_ready(),
        "narration_unavailable_reason": narration_unavailable_reason(),
        "default_voice_id": settings.tts_default_voice_id,
        "min_speed": settings.tts_min_speed,
        "max_speed": settings.tts_max_speed,
        "default_speed": settings.tts_default_speed,
    }


def validate_uploaded_template(path: Path) -> TemplateValidationResult:
    return validate_template_file(path)


def validate_generation_request(
    slides: list[SlideInput],
    *,
    max_slides: int,
    voice_id: str,
    speed: float,
) -> tuple[list[SlideInput], str, float]:
    if not settings.presentation_enabled:
        raise PresentationError("Presentation builder is disabled on this server.")

    if not slides:
        raise PresentationError("Please add at least one slide.")

    if len(slides) > max_slides:
        raise PresentationError(f"You can add up to {max_slides} slides per presentation.")

    normalized_slides: list[SlideInput] = []
    for index, slide in enumerate(slides, start=1):
        title = _normalize_field(slide.title, settings.presentation_max_title_chars)
        body = _normalize_body(slide.body, settings.presentation_max_body_chars)
        narrator = _normalize_optional_narrator(slide.narrator_text)

        if not title and not body:
            raise PresentationError(f"Slide {index} needs a title or slide text.")

        normalized_slides.append(SlideInput(title=title, body=body, narrator_text=narrator))

    has_narration = any(slide.narrator_text for slide in normalized_slides)
    if has_narration:
        if speed < settings.tts_min_speed or speed > settings.tts_max_speed:
            raise PresentationError(
                f"Speech speed must be between {settings.tts_min_speed} and {settings.tts_max_speed}."
            )
        unavailable = narration_unavailable_reason(voice_id)
        if unavailable:
            raise PresentationError(unavailable)
        voice = get_voice(voice_id)
        if not voice:
            raise PresentationError("Please choose a valid voice for narration.")
        for slide in normalized_slides:
            if slide.narrator_text:
                try:
                    validate_synthesis_request(slide.narrator_text, voice_id, speed)
                except TtsError as exc:
                    raise PresentationError(str(exc)) from exc
    else:
        voice = get_voice(voice_id)
        if voice_id and not voice:
            raise PresentationError("Please choose a valid voice.")

    return normalized_slides, voice_id, speed


def _normalize_field(value: str, max_len: int) -> str:
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", value or "")
    cleaned = " ".join(cleaned.split())
    if len(cleaned) > max_len:
        raise PresentationError(f"Text is too long. Please keep it under {max_len} characters.")
    return cleaned


def _normalize_body(value: str, max_len: int) -> str:
    cleaned = (value or "").replace("\r\n", "\n").replace("\r", "\n")
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", cleaned)
    if len(cleaned) > max_len:
        raise PresentationError(f"Slide text is too long. Please keep it under {max_len} characters.")
    return cleaned.strip()


def _normalize_optional_narrator(value: str) -> str:
    if not value or not value.strip():
        return ""
    normalized = normalize_text(value)
    if len(normalized) > settings.tts_max_chars:
        raise PresentationError(
            f"Narrator text is too long. Please keep it under {settings.tts_max_chars} characters."
        )
    return normalized


def _build_presentation(
    *,
    slides: list[SlideInput],
    template_file: Path | None,
    voice_id: str,
    speed: float,
    work_dir: Path,
    operation_id: str | None,
    progress_start: float,
    progress_end: float,
    event_loop: asyncio.AbstractEventLoop | None = None,
) -> Presentation:
    total = len(slides)
    use_black = template_file is None

    if use_black:
        presentation = create_black_presentation()
        layout = find_title_content_layout(presentation)
    else:
        presentation = Presentation(str(template_file))
        clear_slides(presentation)
        layout = find_title_content_layout(presentation)
        if layout is None:
            raise PresentationError(
                "Your template needs at least one slide layout with a title and content area."
            )

    if layout is None:
        raise PresentationError("Could not find a usable slide layout.")

    for index, slide_data in enumerate(slides, start=1):
        progress = progress_start + ((index - 1) / max(total, 1)) * (progress_end - progress_start)
        _report_sync(
            operation_id,
            progress,
            f"Adding text to slide {index} of {total}...",
            event_loop,
        )

        slide = presentation.slides.add_slide(layout)
        if use_black:
            set_black_background(slide)
        apply_slide_text(
            slide,
            slide_data.title,
            slide_data.body,
            dark_theme=use_black,
        )

        if slide_data.narrator_text:
            _report_sync(
                operation_id,
                progress + 2,
                f"Creating narration for slide {index} of {total}...",
                event_loop,
            )
            audio_path = work_dir / f"slide_{index:03d}.wav"
            try:
                synthesize_to_file(slide_data.narrator_text, voice_id, audio_path, speed)
            except TtsError as exc:
                raise PresentationError(
                    f"We couldn't create narration for slide {index}. "
                    "Try shortening the narrator text or removing it for that slide."
                ) from exc

            _report_sync(
                operation_id,
                progress + 4,
                f"Adding sound to slide {index} of {total}...",
                event_loop,
            )
            embed_slide_audio(slide, audio_path)

    return presentation


def _report_sync(
    operation_id: str | None,
    progress: float,
    message: str,
    event_loop: asyncio.AbstractEventLoop | None = None,
) -> None:
    if not operation_id:
        return
    state = progress_tracker.get(operation_id)
    if not state:
        return
    if state.message and state.message != message and state.message not in state.steps:
        state.steps.append(state.message)
    state.progress = min(max(progress, 0.0), 100.0)
    state.message = message
    if event_loop is not None:
        asyncio.run_coroutine_threadsafe(report(operation_id, progress, message), event_loop)


def _generate_blocking(
    *,
    user_id: int,
    job_id: str,
    slides: list[SlideInput],
    template_file: Path | None,
    voice_id: str,
    speed: float,
    operation_id: str,
    event_loop: asyncio.AbstractEventLoop,
) -> Path:
    work_dir = job_dir(user_id, job_id)
    work_dir.mkdir(parents=True, exist_ok=True)
    output_path = job_output_path(user_id, job_id)

    presentation = _build_presentation(
        slides=slides,
        template_file=template_file,
        voice_id=voice_id,
        speed=speed,
        work_dir=work_dir,
        operation_id=operation_id,
        progress_start=25,
        progress_end=85,
        event_loop=event_loop,
    )

    _report_sync(operation_id, 90, "Putting your presentation together...", event_loop)
    presentation.save(str(output_path))
    return output_path


async def run_generation_job(
    *,
    user_id: int,
    job_id: str,
    slides: list[SlideInput],
    template_id: str | None,
    voice_id: str,
    speed: float,
    operation_id: str,
    output_filename: str = "presentation.pptx",
) -> None:
    await report(operation_id, 5, "Getting your presentation ready...")

    template_file: Path | None = None
    if template_id:
        candidate = template_path(user_id, template_id)
        validation = validate_template_file(candidate)
        if not validation.valid:
            await report(operation_id, 100, "Something went wrong")
            await progress_tracker.update(
                operation_id,
                100,
                "Something went wrong",
                done=True,
                success=False,
                error=validation.message,
            )
            return
        template_file = candidate
        await report(operation_id, 10, "Checking your template...")
    else:
        await report(operation_id, 10, "Preparing a default black slide design...")

    await report(operation_id, 20, "Getting your slides ready...")

    loop = asyncio.get_running_loop()
    try:
        await loop.run_in_executor(
            None,
            lambda: _generate_blocking(
                user_id=user_id,
                job_id=job_id,
                slides=slides,
                template_file=template_file,
                voice_id=voice_id,
                speed=speed,
                operation_id=operation_id,
                event_loop=loop,
            ),
        )
    except (PresentationError, TtsError) as exc:
        await progress_tracker.update(
            operation_id,
            100,
            "Something went wrong",
            done=True,
            success=False,
            error=friendly_error(exc),
        )
        _cleanup_job_dir(user_id, job_id)
        return
    except Exception as exc:
        await progress_tracker.update(
            operation_id,
            100,
            "Something went wrong",
            done=True,
            success=False,
            error=friendly_error(exc),
        )
        _cleanup_job_dir(user_id, job_id)
        return

    work_dir = job_dir(user_id, job_id)
    narration_count = sum(1 for slide in slides if slide.narrator_text)
    audio_files = sorted(path.name for path in work_dir.glob("slide_*.wav")) if work_dir.is_dir() else []

    write_job_meta(
        user_id,
        job_id,
        slide_count=len(slides),
        filename=output_filename,
        used_template=template_file is not None,
        slides_with_narration=narration_count,
        audio_files=audio_files,
    )
    await report(operation_id, 100, "Your presentation is ready!")
    await progress_tracker.update(
        operation_id,
        100,
        "Your presentation is ready!",
        done=True,
        success=True,
        result={
            "job_id": job_id,
            "download_url": f"/presentations/{job_id}/download",
            "output_filename": output_filename,
        },
    )


def _cleanup_job_dir(user_id: int, job_id: str) -> None:
    directory = job_dir(user_id, job_id)
    if directory.is_dir():
        shutil.rmtree(directory, ignore_errors=True)


def cleanup_expired_jobs() -> int:
    """Remove presentation jobs older than the configured TTL."""
    root = settings.presentation_dir
    if not root.is_dir():
        return 0

    cutoff = datetime.now(timezone.utc) - timedelta(hours=settings.presentation_job_ttl_hours)
    removed = 0

    for user_dir in root.glob("user_*"):
        jobs_root = user_dir / "jobs"
        if not jobs_root.is_dir():
            continue
        for job_directory in jobs_root.iterdir():
            if not job_directory.is_dir():
                continue
            meta_path = job_directory / "meta.json"
            try:
                if meta_path.is_file():
                    import json

                    created = datetime.fromisoformat(
                        json.loads(meta_path.read_text(encoding="utf-8"))["created_at"]
                    )
                    if created.tzinfo is None:
                        created = created.replace(tzinfo=timezone.utc)
                    if created >= cutoff:
                        continue
                shutil.rmtree(job_directory, ignore_errors=True)
                removed += 1
            except (OSError, ValueError, KeyError):
                shutil.rmtree(job_directory, ignore_errors=True)
                removed += 1

    return removed


def new_job_id() -> str:
    return create_job_id()
