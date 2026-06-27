from __future__ import annotations

"""AskNexa presentation builder API routes."""

import asyncio
import json
import shutil
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user
from app.core.presentations import (
    create_template_id,
    job_output_path,
    read_job_meta,
    sanitize_output_filename,
    template_path,
    user_templates_dir,
)
from app.core.progress import progress_tracker
from app.database import get_db
from app.models.orm import User
from app.schemas import (
    PresentationConfigResponse,
    PresentationGenerateRequest,
    PresentationGenerateResponse,
    PresentationTemplateUploadResponse,
)
from app.services.presentation_service import (
    PresentationError,
    SlideInput,
    get_max_presentation_slides,
    get_public_config,
    new_job_id,
    run_generation_job,
    validate_generation_request,
    validate_uploaded_template,
)

router = APIRouter(prefix="/presentations", tags=["AskNexa Presentations"])


@router.get("/config", response_model=PresentationConfigResponse)
async def get_presentation_config(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Return presentation builder limits and defaults for the UI."""
    max_slides = await get_max_presentation_slides(db)
    return get_public_config(max_slides=max_slides)


@router.post("/templates/upload", response_model=PresentationTemplateUploadResponse)
async def upload_template(
    current_user: Annotated[User, Depends(get_current_user)],
    file: UploadFile = File(...),
):
    """Upload and validate a PowerPoint template."""
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please choose a file to upload.")

    original_name = file.filename
    if not original_name.lower().endswith(".pptx"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PowerPoint files (.pptx) are supported.",
        )

    template_id = create_template_id()
    directory = user_templates_dir(current_user.id)
    directory.mkdir(parents=True, exist_ok=True)
    destination = template_path(current_user.id, template_id)

    try:
        with destination.open("wb") as handle:
            shutil.copyfileobj(file.file, handle)
    finally:
        await file.close()

    validation = validate_uploaded_template(destination)
    if not validation.valid:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=validation.message)

    meta_path = destination.with_name(f"{template_id}.meta.json")
    meta_path.write_text(
        json.dumps({"original_name": original_name, "template_id": template_id}, indent=2),
        encoding="utf-8",
    )

    return PresentationTemplateUploadResponse(
        template_id=template_id,
        filename=original_name,
        valid=True,
        message=validation.message,
        layout_name=validation.layout_name,
    )


@router.post("/generate", response_model=PresentationGenerateResponse)
async def generate_presentation(
    request: PresentationGenerateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Build a presentation with slide text and optional narration."""
    max_slides = await get_max_presentation_slides(db)
    slides = [
        SlideInput(title=slide.title, body=slide.body, narrator_text=slide.narrator_text)
        for slide in request.slides
    ]

    try:
        normalized_slides, voice_id, speed = validate_generation_request(
            slides,
            max_slides=max_slides,
            voice_id=request.voice_id,
            speed=request.speed,
        )
    except PresentationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if request.template_id:
        template_file = template_path(current_user.id, request.template_id)
        validation = validate_uploaded_template(template_file)
        if not validation.valid:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=validation.message)

    job_id = new_job_id()
    operation_id = progress_tracker.create_operation()
    output_filename = sanitize_output_filename(request.output_filename or "")

    asyncio.create_task(
        run_generation_job(
            user_id=current_user.id,
            job_id=job_id,
            slides=normalized_slides,
            template_id=request.template_id,
            voice_id=voice_id,
            speed=speed,
            operation_id=operation_id,
            output_filename=output_filename,
        )
    )

    return PresentationGenerateResponse(
        job_id=job_id,
        operation_id=operation_id,
        download_url=f"/presentations/{job_id}/download",
    )


@router.get("/templates/{template_id}/download")
async def download_template(
    template_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Download an uploaded template from the current session (for project export)."""
    path = template_path(current_user.id, template_id)
    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found.")

    download_name = "template.pptx"
    meta_path = path.with_name(f"{template_id}.meta.json")
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("original_name"):
                download_name = sanitize_output_filename(meta["original_name"], default="template.pptx")
        except (OSError, json.JSONDecodeError):
            pass

    return FileResponse(
        path=path,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename=download_name,
    )


@router.get("/{job_id}/download")
async def download_presentation(
    job_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Download a generated presentation (scoped to the current user)."""
    meta = read_job_meta(current_user.id, job_id)
    if not meta:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Presentation not found")

    output_path = job_output_path(current_user.id, job_id)
    if not output_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Your presentation is not ready yet. Please wait for generation to finish.",
        )

    return FileResponse(
        path=output_path,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename=meta.get("filename", "presentation.pptx"),
    )
