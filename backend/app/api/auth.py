from __future__ import annotations

"""AskNexa authentication API routes."""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.auth import authenticate_user, create_access_token, get_current_user, hash_password, verify_password
from app.core.password_policy import (
    get_password_requirement_labels,
    password_strength_error,
    validate_password_strength,
)
from app.database import get_db
from app.models.orm import User
from app.schemas import ChangePasswordRequest, LoginRequest, TokenResponse, UserResponse

router = APIRouter(prefix="/auth", tags=["AskNexa Auth"])
settings = get_settings()


@router.post("/login", response_model=TokenResponse)
async def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Authenticate user and return AskNexa JWT token."""
    user = await authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(
        data={"sub": user.username, "uid": user.id, "role": user.role.value},
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
    )
    return TokenResponse(
        access_token=token,
        must_change_password=user.must_change_password,
        role=user.role,
    )


@router.post("/login/json", response_model=TokenResponse)
async def login_json(
    request: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """JSON-based login for AskNexa frontend."""
    user = await authenticate_user(db, request.username, request.password)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect password")

    token = create_access_token(
        data={"sub": user.username, "uid": user.id, "role": user.role.value},
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
    )
    return TokenResponse(
        access_token=token,
        must_change_password=user.must_change_password,
        role=user.role,
    )


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: Annotated[User, Depends(get_current_user)]):
    """Return current AskNexa user profile."""
    return current_user


@router.get("/password-requirements")
async def password_requirements():
    """Return AskNexa password strength rules for client-side validation."""
    return {"requirements": get_password_requirement_labels()}


@router.post("/change-password")
async def change_password(
    request: ChangePasswordRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Change password for AskNexa user (required on first login)."""
    if not verify_password(request.current_password, current_user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")

    is_valid, failures = validate_password_strength(request.new_password)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=password_strength_error(failures),
        )

    current_user.hashed_password = hash_password(request.new_password)
    current_user.must_change_password = False
    return {"success": True, "message": "Password changed successfully"}
