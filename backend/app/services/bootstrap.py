from __future__ import annotations

"""AskNexa application bootstrap - admin user and default settings."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.auth import hash_password
from app.models.orm import AppSettings, User, UserRole

settings = get_settings()


async def bootstrap_admin(db: AsyncSession) -> None:
    """Create default AskNexa admin user if no users exist."""
    result = await db.execute(select(User))
    if result.scalars().first():
        return

    admin = User(
        username=settings.default_admin_username,
        hashed_password=hash_password(settings.default_admin_password),
        role=UserRole.ADMIN,
        must_change_password=True,
        is_active=True,
    )
    db.add(admin)


async def bootstrap_settings(db: AsyncSession) -> None:
    """Initialize AskNexa default application settings."""
    result = await db.execute(select(AppSettings).where(AppSettings.id == 1))
    if result.scalar_one_or_none():
        return

    app_settings = AppSettings(
        id=1,
        active_llm_model=settings.default_llm_model,
        max_presentation_slides=settings.presentation_default_max_slides,
    )
    db.add(app_settings)
