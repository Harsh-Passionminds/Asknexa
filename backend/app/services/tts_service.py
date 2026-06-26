from __future__ import annotations

"""AskNexa offline text-to-speech via Piper."""

import asyncio
import json
import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import get_settings
from app.core.progress import progress_tracker
from app.core.tts import (
    get_voice,
    job_audio_path,
    normalize_text,
    narration_unavailable_reason,
    piper_is_available,
    tts_engine_ready,
    voice_is_available,
)
from app.core.tts import VOICES

settings = get_settings()


class TtsError(Exception):
    """Raised when AskNexa TTS synthesis fails."""


def validate_synthesis_request(text: str, voice_id: str, speed: float) -> tuple[str, str, float]:
    if not settings.tts_enabled:
        raise TtsError("Text to audio is disabled on this server.")

    if not piper_is_available():
        raise TtsError(
            "The speech engine is not set up on this server. "
            "Ask your administrator to run the offline bundle setup."
        )

    voice = get_voice(voice_id)
    if not voice:
        raise TtsError(f"Unknown voice: {voice_id}")

    unavailable = narration_unavailable_reason(voice_id)
    if unavailable:
        raise TtsError(unavailable)

    normalized = normalize_text(text)
    if not normalized:
        raise TtsError("Text cannot be empty.")

    if len(normalized) > settings.tts_max_chars:
        raise TtsError(f"Text exceeds the maximum length of {settings.tts_max_chars} characters.")

    if speed < settings.tts_min_speed or speed > settings.tts_max_speed:
        raise TtsError(
            f"Speed must be between {settings.tts_min_speed} and {settings.tts_max_speed}."
        )

    return normalized, voice_id, speed


def _synthesize_blocking(text: str, voice_id: str, user_id: int, job_id: str, speed: float) -> Path:
    output_path = job_audio_path(user_id, job_id)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    return synthesize_to_file(text, voice_id, output_path, speed)


def synthesize_to_file(text: str, voice_id: str, output_path: Path, speed: float) -> Path:
    """Generate speech audio to a specific file path using Piper."""
    voice = get_voice(voice_id)
    if not voice:
        raise TtsError(f"Unknown voice: {voice_id}")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    length_scale = 1.0 / speed
    command = [
        str(settings.tts_piper_binary),
        "--model",
        str(voice.model_path),
        "--config",
        str(voice.config_path),
        "--output_file",
        str(output_path),
        "--length_scale",
        str(length_scale),
    ]

    try:
        env = os.environ.copy()
        piper_lib_dir = str(settings.tts_piper_binary.parent)
        env["LD_LIBRARY_PATH"] = (
            f"{piper_lib_dir}:{env['LD_LIBRARY_PATH']}" if env.get("LD_LIBRARY_PATH") else piper_lib_dir
        )
        subprocess.run(
            command,
            input=text.encode("utf-8"),
            check=True,
            capture_output=True,
            timeout=settings.tts_timeout_seconds,
            env=env,
            cwd=piper_lib_dir,
        )
    except subprocess.TimeoutExpired as exc:
        raise TtsError("Speech generation timed out. Try shorter text or a slower speed.") from exc
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr.decode("utf-8", errors="replace").strip()
        raise TtsError(stderr or "Piper failed to generate audio.") from exc

    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise TtsError("Audio file was not created.")

    return output_path


async def run_synthesis_job(
    *,
    user_id: int,
    job_id: str,
    text: str,
    voice_id: str,
    speed: float,
    operation_id: str,
) -> None:
    """Generate speech in a background task."""
    await progress_tracker.update(operation_id, 10, "Preparing text...")
    await progress_tracker.update(operation_id, 30, "Generating speech...")

    loop = asyncio.get_running_loop()
    try:
        await loop.run_in_executor(
            None,
            _synthesize_blocking,
            text,
            voice_id,
            user_id,
            job_id,
            speed,
        )
    except TtsError as exc:
        await progress_tracker.update(
            operation_id,
            100,
            "Failed",
            done=True,
            success=False,
            error=str(exc),
        )
        _cleanup_job_dir(user_id, job_id)
        return

    await progress_tracker.update(operation_id, 90, "Saving audio file...")
    await progress_tracker.update(
        operation_id,
        100,
        "Audio ready",
        done=True,
        success=True,
    )


def _cleanup_job_dir(user_id: int, job_id: str) -> None:
    directory = settings.tts_dir / f"user_{user_id}" / job_id
    if directory.is_dir():
        shutil.rmtree(directory, ignore_errors=True)


def cleanup_expired_jobs() -> int:
    """Remove TTS jobs older than the configured TTL."""
    if not settings.tts_dir.is_dir():
        return 0

    cutoff = datetime.now(timezone.utc) - timedelta(hours=settings.tts_job_ttl_hours)
    removed = 0

    for user_dir in settings.tts_dir.glob("user_*"):
        if not user_dir.is_dir():
            continue
        for job_directory in user_dir.iterdir():
            if not job_directory.is_dir():
                continue
            meta_path = job_directory / "meta.json"
            try:
                if meta_path.is_file():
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


def list_voice_options() -> list[dict]:
    return [
        {
            "id": voice.id,
            "label": voice.label,
            "locale": voice.locale,
            "gender": voice.gender,
            "available": voice_is_available(voice.id),
        }
        for voice in VOICES.values()
    ]


def get_public_config() -> dict:
    return {
        "enabled": settings.tts_enabled,
        "engine_ready": tts_engine_ready(),
        "max_chars": settings.tts_max_chars,
        "min_speed": settings.tts_min_speed,
        "max_speed": settings.tts_max_speed,
        "default_speed": settings.tts_default_speed,
        "default_voice_id": settings.tts_default_voice_id,
        "output_format": settings.tts_output_format,
    }
