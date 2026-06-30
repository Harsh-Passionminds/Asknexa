from __future__ import annotations

"""AskNexa admin API routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.auth import get_current_admin, hash_password, sanitize_error_for_user
from app.core.password_policy import password_strength_error, validate_password_strength
from app.database import get_db
from app.models.orm import AppSettings, User
from app.schemas import ModelSettingsResponse, ModelSettingsUpdate, AdminResetPasswordRequest, UserCreateRequest, UserResponse, PresentationSettingsResponse, PresentationSettingsUpdate
from app.services.llm import ollama_service
from app.services.presentation_service import get_max_presentation_slides

router = APIRouter(prefix="/admin", tags=["AskNexa Admin"])
settings = get_settings()


@router.get("/users", response_model=list[UserResponse])
async def list_users(
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """List all AskNexa users (admin only)."""
    result = await db.execute(select(User).order_by(User.created_at))
    return result.scalars().all()


@router.post("/users", response_model=UserResponse)
async def create_user(
    request: UserCreateRequest,
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Create a new AskNexa user (admin only)."""
    existing = await db.execute(select(User).where(User.username == request.username))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already exists")

    is_valid, failures = validate_password_strength(request.password)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=password_strength_error(failures),
        )

    user = User(
        username=request.username,
        hashed_password=hash_password(request.password),
        role=request.role,
        must_change_password=True,
        is_active=True,
    )
    db.add(user)
    await db.flush()
    return user


@router.delete("/users/{user_id}")
async def deactivate_user(
    user_id: int,
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Deactivate an AskNexa user (admin only)."""
    if user_id == admin.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deactivate yourself")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    user.is_active = False
    return {"success": True, "message": f"User {user.username} deactivated"}


@router.post("/users/{user_id}/reset-password")
async def reset_user_password(
    user_id: int,
    request: AdminResetPasswordRequest,
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Reset another user's password (admin only)."""
    if user_id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use Change Password in Settings to update your own password",
        )

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    is_valid, failures = validate_password_strength(request.new_password)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=password_strength_error(failures),
        )

    user.hashed_password = hash_password(request.new_password)
    user.must_change_password = True
    return {"success": True, "message": f"Password reset for {user.username}"}


@router.get("/models", response_model=ModelSettingsResponse)
async def get_model_settings(
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Get AskNexa LLM model settings (admin only)."""
    result = await db.execute(select(AppSettings).where(AppSettings.id == 1))
    app_settings = result.scalar_one_or_none()
    active = app_settings.active_llm_model if app_settings else settings.default_llm_model

    installed = await ollama_service.list_models()
    available = installed if installed else settings.available_llm_models

    return ModelSettingsResponse(active_llm_model=active, available_models=available)


@router.put("/models", response_model=ModelSettingsResponse)
async def update_model_settings(
    request: ModelSettingsUpdate,
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Update active AskNexa LLM model (admin only)."""
    result = await db.execute(select(AppSettings).where(AppSettings.id == 1))
    app_settings = result.scalar_one_or_none()
    if not app_settings:
        app_settings = AppSettings(id=1, active_llm_model=request.active_llm_model)
        db.add(app_settings)
    else:
        app_settings.active_llm_model = request.active_llm_model

    installed = await ollama_service.list_models()
    available = installed if installed else settings.available_llm_models

    return ModelSettingsResponse(
        active_llm_model=request.active_llm_model,
        available_models=available,
    )


@router.get("/presentation-settings", response_model=PresentationSettingsResponse)
async def get_presentation_settings(
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Get presentation builder limits (admin only)."""
    max_slides = await get_max_presentation_slides(db)
    return PresentationSettingsResponse(max_slides=max_slides)


@router.put("/presentation-settings", response_model=PresentationSettingsResponse)
async def update_presentation_settings(
    request: PresentationSettingsUpdate,
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Update presentation builder limits (admin only)."""
    result = await db.execute(select(AppSettings).where(AppSettings.id == 1))
    app_settings = result.scalar_one_or_none()
    if not app_settings:
        app_settings = AppSettings(
            id=1,
            active_llm_model=settings.default_llm_model,
            max_presentation_slides=request.max_slides,
        )
        db.add(app_settings)
    else:
        app_settings.max_presentation_slides = request.max_slides

    return PresentationSettingsResponse(max_slides=request.max_slides)


@router.get("/health")
async def system_health(
    admin: Annotated[User, Depends(get_current_admin)],
):
    """Check AskNexa system health (admin only, shows detailed status)."""
    ollama_ok = await ollama_service.health_check()
    from app.services.vector_store import get_indexed_chunk_count
    from app.core.ocr import ocr_engine_ready, ocr_unavailable_reason, tesseract_is_available
    from app.core.tts import any_voice_available, narration_unavailable_reason, piper_is_available, tts_engine_ready

    return {
        "asknexa_version": settings.app_version,
        "ollama_reachable": ollama_ok,
        "ollama_url": settings.ollama_base_url,
        "default_model": settings.default_llm_model,
        "tts_engine_ready": tts_engine_ready(),
        "tts_piper_installed": piper_is_available(),
        "tts_voices_available": any_voice_available(),
        "tts_unavailable_reason": narration_unavailable_reason(),
        "ocr_enabled": settings.ocr_enabled,
        "ocr_available": ocr_engine_ready(),
        "ocr_tesseract_installed": tesseract_is_available(),
        "ocr_unavailable_reason": ocr_unavailable_reason(),
        "ocr_languages": settings.ocr_languages,
        "indexed_chunks": get_indexed_chunk_count(admin.id),
    }
