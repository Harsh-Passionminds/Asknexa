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
    presentation_export: Optional[dict] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[int] = None
    use_rag: bool = True
    document_ids: Optional[list[int]] = None
    include_suggested_content: bool = True
    show_sources: bool = True
    template: Optional[str] = None


class ChatSendResponse(BaseModel):
    operation_id: str


class ChatResponse(BaseModel):
    session_id: int
    message: ChatMessageResponse
    assistant_message: ChatMessageResponse
    synthesis_mode: Optional[str] = None
    coverage_report: Optional[list[str]] = None


class DocumentSectionResponse(BaseModel):
    title: str
    level: int
    document_id: int
    filename: str
    chunk_count: int = 0


class DocumentOutlineResponse(BaseModel):
    document_id: int
    filename: str
    sections: list[DocumentSectionResponse]
    keywords: list[str] = []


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
    steps: list[str] = []
    done: bool = False
    success: Optional[bool] = None
    error: Optional[str] = None
    cancelled: bool = False
    result: Optional[dict] = None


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


class PresentationSlideInput(BaseModel):
    title: str = ""
    body: str = ""
    narrator_text: str = ""


class PresentationGenerateRequest(BaseModel):
    template_id: Optional[str] = None
    voice_id: str = "en_us_female"
    speed: float = 1.0
    output_filename: Optional[str] = None
    slides: list[PresentationSlideInput] = Field(min_length=1)


class PresentationGenerateResponse(BaseModel):
    job_id: str
    operation_id: str
    download_url: str


class PresentationConfigResponse(BaseModel):
    enabled: bool
    max_slides: int
    max_title_chars: int
    max_body_chars: int
    max_narrator_chars: int
    max_template_mb: int
    tts_ready: bool
    narration_unavailable_reason: Optional[str] = None
    default_voice_id: str
    min_speed: float
    max_speed: float
    default_speed: float


class PresentationTemplateUploadResponse(BaseModel):
    template_id: str
    filename: str
    valid: bool
    message: str
    layout_name: Optional[str] = None


class PresentationSettingsResponse(BaseModel):
    max_slides: int


class PresentationSettingsUpdate(BaseModel):
    max_slides: int = Field(ge=1, le=200)
