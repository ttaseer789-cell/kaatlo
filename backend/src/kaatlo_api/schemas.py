"""Pydantic v2 request and response schemas for Kaatlo API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class MessageResponse(BaseModel):
    message: str


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    turnstile_token: str | None = Field(default=None, max_length=4096)


class RegisterResponse(BaseModel):
    message: str


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10, max_length=512)


class VerifyEmailResponse(MessageResponse):
    status: Literal["verified", "already_verified"] = "verified"


class ResendVerificationRequest(BaseModel):
    email: EmailStr
    turnstile_token: str | None = Field(default=None, max_length=4096)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    turnstile_token: str | None = Field(default=None, max_length=4096)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr
    turnstile_token: str | None = Field(default=None, max_length=4096)


class ForgotPasswordResponse(BaseModel):
    message: str


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=512)
    new_password: str = Field(min_length=8, max_length=128)
    turnstile_token: str | None = Field(default=None, max_length=4096)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class UpdateProfileRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    default_caption_language: Literal["auto", "en", "ur", "hi", "ar"] | None = None
    default_caption_style: dict | None = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    is_email_verified: bool
    plan_tier: str
    default_caption_language: str
    default_caption_style: dict
    created_at: datetime


class AuthResponse(BaseModel):
    user: UserResponse


class UploadInitiateRequest(BaseModel):
    filename: str = Field(min_length=5, max_length=255)
    content_type: str = Field(default="video/mp4", max_length=100)
    file_size_bytes: int = Field(gt=0)
    title: str | None = Field(default=None, max_length=200)
    language_preference: Literal["auto", "en", "ur", "hi", "ar"] = "auto"
    ownership_confirmed: bool


class PresignedPartResponse(BaseModel):
    part_number: int
    url: str


class UploadInitiateResponse(BaseModel):
    project_id: str
    upload_id: str
    part_size_bytes: int
    parts: list[PresignedPartResponse]


class CompletedPartSchema(BaseModel):
    part_number: int = Field(ge=1)
    etag: str = Field(min_length=1, max_length=255)


class UploadCompleteRequest(BaseModel):
    parts: list[CompletedPartSchema] = Field(min_length=1)
    auto_process: bool = True


class ProjectUpdateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    original_filename: str
    content_type: str
    file_size_bytes: int
    duration_seconds: float | None
    video_width: int | None
    video_height: int | None
    language_preference: str
    ownership_confirmed: bool
    status: str
    error_message: str | None
    detected_language: str | None = None
    language_probability: float | None = None
    language_confidence: float | None = None
    transcript_warning: str | None = None
    ai_provider_used: str | None = None
    ai_model_used: str | None = None
    processing_attempts: int = 0
    transcription_seconds: float | None = None
    llm_calls: int = 0
    processing_minutes_billed: float = 0.0
    status_history: list[dict] = Field(default_factory=list)
    clips_count: int = 0
    created_at: datetime
    updated_at: datetime
    preview_url: str | None = None


class ProjectListResponse(BaseModel):
    projects: list[ProjectResponse]


def extract_framing_mode(style: dict | None) -> Literal["auto", "fill", "fit"]:
    raw = (style or {}).get("framing_mode", "auto")
    return raw if raw in ("auto", "fill", "fit") else "auto"


class ClipResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    clip_index: int
    title: str
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    sentence_start_idx: int
    sentence_end_idx: int
    value_score: float
    score_breakdown: dict
    selection_reason: str
    key_takeaway: str | None
    context_risk: str
    context_reason: str
    context_suggested_fix: str | None
    context_auto_fix_applied: bool
    transcript_excerpt: str
    captions_json: list[dict]
    caption_style: dict
    framing_mode: Literal["auto", "fill", "fit"] = "auto"
    full_video_note: str
    end_card_text: str | None
    video_url: str
    srt_url: str
    vtt_url: str
    created_at: datetime


class ClipListResponse(BaseModel):
    clips: list[ClipResponse]


class CaptionCueSchema(BaseModel):
    start: float = Field(ge=0.0)
    end: float = Field(gt=0.0)
    text: str = Field(max_length=500)


class ClipDetailResponse(ClipResponse):
    project_title: str
    source_duration_seconds: float | None
    source_width: int | None = None
    source_height: int | None = None
    source_video_url: str | None
    detected_language: str | None
    language_probability: float | None
    language_confidence: float | None = None
    transcript_warning: str | None
    user_plan_tier: str


class ClipUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    start_seconds: float | None = Field(default=None, ge=0.0)
    end_seconds: float | None = Field(default=None, gt=0.0)
    captions_json: list[CaptionCueSchema] | None = None
    caption_style: dict | None = None
    framing_mode: Literal["auto", "fill", "fit"] | None = None
    key_takeaway: str | None = Field(default=None, max_length=400)
    full_video_note: str | None = Field(default=None, max_length=400)
    end_card_text: str | None = Field(default=None, max_length=200)


class ClipTranslateCaptionsRequest(BaseModel):
    target_language: Literal["en", "ur", "ar", "hi"]
    auto_export: bool = True


class ClipExportMeta(BaseModel):
    width: int
    height: int
    duration_seconds: float
    contrast_ratio: float
    contrast_warning: str | None
    is_rtl: bool
    font_used: str
    crop_strategy: str
    watermarked: bool


class ClipExportResponse(BaseModel):
    clip: ClipDetailResponse
    export_meta: ClipExportMeta


class PlanInfoSchema(BaseModel):
    tier: str
    name: str
    monthly_minutes: float
    price_pkr: int
    price_usd_cents: int
    watermarked: bool
    supports_rollover: bool


class BillingEventSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    event_type: str
    plan_tier: str
    amount_usd_cents: int
    amount_pkr: int
    description: str
    is_test_event: bool
    created_at: datetime


class UsageRecordSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str | None
    project_title: str | None = None
    minutes_charged: float
    from_carried_over: float
    from_current_period: float
    transcription_seconds: float | None
    llm_calls: int
    created_at: datetime


class ImpactApplicationRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    role: Literal["student", "educator", "nonprofit"]
    organization: str = Field(min_length=2, max_length=200)
    use_case: str | None = Field(default=None, max_length=1000)


class ImpactApplicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: str
    role: str
    organization: str
    use_case: str | None
    status: str
    created_at: datetime


class BillingSummaryResponse(BaseModel):
    plan_tier: str
    plan_name: str
    status: str
    current_period_start: datetime
    current_period_end: datetime
    current_period_allowance_minutes: float
    current_period_used_minutes: float
    current_period_remaining_minutes: float
    carried_over_minutes: float
    carried_over_used_minutes: float
    carried_over_remaining_minutes: float
    total_used_minutes: float
    total_remaining_minutes: float
    cancel_at_period_end: bool
    cancelled_at: datetime | None
    payment_provider: str
    payment_provider_configured: bool
    dev_tools_enabled: bool
    plans: list[PlanInfoSchema]
    billing_history: list[BillingEventSchema]
    usage_records: list[UsageRecordSchema]
    impact_applications: list[ImpactApplicationResponse]


class CheckoutRequest(BaseModel):
    target_plan: Literal["creator", "studio"]
    currency: Literal["PKR", "USD"] = "PKR"


class DevSetPlanRequest(BaseModel):
    plan_tier: Literal["free", "creator", "studio"]


class SupportContactRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    message: str = Field(min_length=10, max_length=4000)
    topic: Literal["support", "copyright"] = "support"
    turnstile_token: str | None = Field(default=None, max_length=4096)
