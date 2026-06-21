from __future__ import annotations

"""AskNexa text-to-speech API routes."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse

from app.core.auth import get_current_user
from app.core.progress import progress_tracker
from app.core.tts import create_job_id, job_audio_path, read_job_meta, write_job_meta
from app.models.orm import User
from app.schemas import (
    TtsConfigResponse,
    TtsSynthesizeRequest,
    TtsSynthesizeResponse,
    TtsVoiceResponse,
)
from app.services.tts_service import (
    TtsError,
    get_public_config,
    list_voice_options,
    run_synthesis_job,
    validate_synthesis_request,
)

router = APIRouter(prefix="/tts", tags=["AskNexa Text to Audio"])


@router.get("/config", response_model=TtsConfigResponse)
async def get_tts_config(
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Return text-to-audio limits and defaults for the UI."""
    return get_public_config()


@router.get("/voices", response_model=list[TtsVoiceResponse])
async def list_voices(
    current_user: Annotated[User, Depends(get_current_user)],
):
    """List available Piper voices for text-to-audio."""
    return list_voice_options()


@router.post("/synthesize", response_model=TtsSynthesizeResponse)
async def synthesize_text(
    request: TtsSynthesizeRequest,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Convert user text to downloadable speech (runs in background)."""
    try:
        normalized, voice_id, speed = validate_synthesis_request(
            request.text, request.voice_id, request.speed
        )
    except TtsError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    job_id = create_job_id()
    operation_id = progress_tracker.create_operation()
    write_job_meta(
        current_user.id,
        job_id,
        voice_id=voice_id,
        text_length=len(normalized),
        speed=speed,
    )

    asyncio.create_task(
        run_synthesis_job(
            user_id=current_user.id,
            job_id=job_id,
            text=normalized,
            voice_id=voice_id,
            speed=speed,
            operation_id=operation_id,
        )
    )

    return TtsSynthesizeResponse(
        job_id=job_id,
        operation_id=operation_id,
        download_url=f"/tts/{job_id}/download",
    )


@router.get("/{job_id}/download")
async def download_audio(
    job_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Download a generated audio file (scoped to the current user)."""
    meta = read_job_meta(current_user.id, job_id)
    if not meta:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio not found")

    audio_path = job_audio_path(current_user.id, job_id)
    if not audio_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio is not ready yet. Wait for generation to finish.",
        )

    return FileResponse(
        path=audio_path,
        media_type="audio/wav",
        filename=meta.get("filename", "speech.wav"),
    )
