from __future__ import annotations

"""AskNexa Pydantic request/response schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from app.models.orm import UserRole


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    must_change_password: bool = False
    role: UserRole


class LoginRequest(BaseModel):
    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class AdminResetPasswordRequest(BaseModel):
    new_password: str


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str
    role: UserRole = UserRole.USER


class UserResponse(BaseModel):
    id: int
    username: str
    role: UserRole
    must_change_password: bool
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatSessionResponse(BaseModel):
    id: int
    title: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ChatMessageResponse(BaseModel):
    id: int
    role: str
    content: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[int] = None
    use_rag: bool = True
    document_ids: Optional[list[int]] = None
    template: Optional[str] = None


class ChatResponse(BaseModel):
    session_id: int
    message: ChatMessageResponse
    assistant_message: ChatMessageResponse


class DocumentResponse(BaseModel):
    id: int
    filename: str
    original_name: str
    file_type: str
    status: str
    chunk_count: int
    error_message: Optional[str]
    uploaded_by: int
    created_at: datetime

    model_config = {"from_attributes": True}


class ModelSettingsResponse(BaseModel):
    active_llm_model: str
    available_models: List[str]


class ModelSettingsUpdate(BaseModel):
    active_llm_model: str


class MarketingTemplateRequest(BaseModel):
    template_type: str
    topic: str
    session_id: Optional[int] = None
    additional_context: str = ""


class OperationResult(BaseModel):
    success: bool
    message: str
    detail: Optional[str] = None


class ProgressEvent(BaseModel):
    operation_id: str
    progress: float
    message: str
    done: bool = False
    success: Optional[bool] = None
    error: Optional[str] = None


class TtsVoiceResponse(BaseModel):
    id: str
    label: str
    locale: str
    gender: str
    available: bool


class TtsConfigResponse(BaseModel):
    enabled: bool
    engine_ready: bool
    max_chars: int
    min_speed: float
    max_speed: float
    default_speed: float
    default_voice_id: str
    output_format: str


class TtsSynthesizeRequest(BaseModel):
    text: str = Field(min_length=1)
    voice_id: str
    speed: float = 1.0


class TtsSynthesizeResponse(BaseModel):
    job_id: str
    operation_id: str
    download_url: str
