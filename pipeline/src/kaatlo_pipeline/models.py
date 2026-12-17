"""Typed domain models for Kaatlo's clipping, ranking, context-safety, and rendering pipeline."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, computed_field, field_validator


FramingMode = Literal["auto", "fill", "fit"]


class MediaInfo(BaseModel):
    """Metadata verified via ffprobe (never trusted from file extension alone)."""

    path: str
    container_format: str
    duration_seconds: float = Field(gt=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    rotation: int = Field(default=0)
    fps: float = Field(gt=0)
    video_codec: str
    audio_codec: str | None = None
    has_audio: bool
    file_size_bytes: int = Field(ge=0)


class WordTimestamp(BaseModel):
    """Single transcribed word with start/end timestamps in seconds."""

    word: str
    start: float = Field(ge=0)
    end: float = Field(ge=0)
    probability: float = Field(default=1.0, ge=0.0, le=1.0)


class SentenceUnit(BaseModel):
    """Complete sentence or natural spoken thought unit aligned to word timestamps."""

    index: int = Field(ge=0)
    text: str
    start: float = Field(ge=0)
    end: float = Field(ge=0)
    words: list[WordTimestamp] = Field(default_factory=list)
    avg_probability: float = Field(default=1.0, ge=0.0, le=1.0)

    @computed_field
    @property
    def duration(self) -> float:
        return round(max(0.0, self.end - self.start), 3)


class TranscriptResult(BaseModel):
    """Structured transcription result with detected language and confidence warnings."""

    language: str
    language_probability: float = Field(ge=0.0, le=1.0)
    low_confidence_warning: str | None = None
    duration_seconds: float = Field(ge=0.0)
    words: list[WordTimestamp]
    sentences: list[SentenceUnit]
    full_text: str
    model_name: str
    transcription_seconds: float = Field(ge=0.0)

    @computed_field
    @property
    def language_confidence(self) -> float:
        return self.language_probability


# Deterministic weighted rubric — Value over Virality.
VALUE_SCORE_WEIGHTS: dict[str, float] = {
    "standalone_clarity": 0.22,
    "thought_completeness": 0.22,
    "honest_hook": 0.14,
    "usefulness": 0.20,
    "storytelling": 0.12,
    "conversational_flow": 0.10,
}


class ValueScoreBreakdown(BaseModel):
    """Six-dimension Value Score rubric (0-100 each). Never a virality metric."""

    standalone_clarity: float = Field(ge=0, le=100)
    thought_completeness: float = Field(ge=0, le=100)
    honest_hook: float = Field(ge=0, le=100)
    usefulness: float = Field(ge=0, le=100)
    storytelling: float = Field(ge=0, le=100)
    conversational_flow: float = Field(ge=0, le=100)

    @computed_field
    @property
    def weighted_value_score(self) -> float:
        total = (
            self.standalone_clarity * VALUE_SCORE_WEIGHTS["standalone_clarity"]
            + self.thought_completeness * VALUE_SCORE_WEIGHTS["thought_completeness"]
            + self.honest_hook * VALUE_SCORE_WEIGHTS["honest_hook"]
            + self.usefulness * VALUE_SCORE_WEIGHTS["usefulness"]
            + self.storytelling * VALUE_SCORE_WEIGHTS["storytelling"]
            + self.conversational_flow * VALUE_SCORE_WEIGHTS["conversational_flow"]
        )
        return round(total, 1)


class ContextRiskLevel(str, Enum):
    """Context-safety classification for a standalone clip."""

    NONE = "none"
    LOW = "low"
    HIGH = "high"


class ContextSafetyResult(BaseModel):
    """Transparent context-safety evaluation against surrounding transcript."""

    context_risk: ContextRiskLevel
    reason: str
    suggested_fix: str | None = None
    suggested_sentence_start_idx: int | None = None
    suggested_sentence_end_idx: int | None = None
    auto_fix_applied: bool = False

    @computed_field
    @property
    def badge_label(self) -> str:
        if self.context_risk == ContextRiskLevel.NONE:
            return "Safe"
        if self.context_risk == ContextRiskLevel.LOW:
            return "Check context"
        return "Needs attention"


class ClipCandidate(BaseModel):
    """A sentence-aligned clip candidate with value scores and context-safety state."""

    id: str
    title: str
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    sentence_start_idx: int = Field(ge=0)
    sentence_end_idx: int = Field(ge=0)
    source_mode: Literal["ai_ranked", "manual_range"] = "ai_ranked"
    scores: ValueScoreBreakdown | None = None
    value_score: float | None = Field(default=None, ge=0, le=100)
    selection_reason: str
    key_takeaway: str | None = None
    context_safety: ContextSafetyResult | None = None
    transcript_excerpt: str
    full_video_description_line: str = (
        "Watch the full video for complete context and discussion."
    )

    @computed_field
    @property
    def duration(self) -> float:
        return round(max(0.0, self.end - self.start), 3)

    @field_validator("end")
    @classmethod
    def validate_end_after_start(cls, v: float, info) -> float:
        start = info.data.get("start")
        if start is not None and v <= start:
            raise ValueError("Clip end timestamp must be strictly greater than start.")
        return v


class CaptionStyle(BaseModel):
    """Accessible caption appearance settings."""

    preset: Literal["high_contrast_box", "clean_outline", "minimal_bottom"] = (
        "high_contrast_box"
    )
    font_name: str | None = None
    font_size: int = Field(default=58, ge=24, le=120)
    primary_color: str = Field(default="#FFFFFF")
    background_color: str = Field(default="#0F172A")
    background_opacity: float = Field(default=0.82, ge=0.0, le=1.0)
    outline_color: str = Field(default="#0F172A")
    outline_width: int = Field(default=3, ge=0, le=10)
    position: Literal["bottom", "center", "top"] = "bottom"
    framing_mode: FramingMode = "auto"
    rtl_override: bool | None = None
    end_card_text: str | None = None


class AnalysisResult(BaseModel):
    """Output of the AI ranking + context-safety stage."""

    provider: str
    model: str
    clips: list[ClipCandidate]
    llm_calls: int = Field(ge=0)
    schema_retries: int = Field(default=0, ge=0)


class ExportedClipArtifact(BaseModel):
    """Paths and verification info for an exported 9:16 captioned clip."""

    clip_id: str
    source_mode: Literal["ai_ranked", "manual_range"]
    mp4_path: str
    srt_path: str
    vtt_path: str
    ass_path: str
    contrast_ratio: float
    contrast_warning: str | None = None
    is_rtl: bool
    font_used: str
    crop_strategy: str
    verified_media: MediaInfo


class PipelineRunReport(BaseModel):
    """Complete structured report emitted by the Phase 0 CLI."""

    input_media: MediaInfo
    transcript_language: str
    transcript_language_probability: float
    transcript_low_confidence_warning: str | None = None
    sentence_count: int
    word_count: int
    transcription_seconds: float
    analysis_status: Literal["completed", "not_configured", "failed"]
    analysis_message: str
    provider: str | None = None
    model: str | None = None
    llm_calls: int = 0
    clips: list[ClipCandidate] = Field(default_factory=list)
    exported_clips: list[ExportedClipArtifact] = Field(default_factory=list)
