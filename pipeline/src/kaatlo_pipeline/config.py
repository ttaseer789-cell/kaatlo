"""Environment-driven settings for the Kaatlo pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class PipelineSettings(BaseSettings):
    """Configuration loaded from environment variables or a local .env file."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # AI analysis provider
    llm_provider: Literal["anthropic", "openai_compatible", "ollama"] = Field(
        default="anthropic",
        alias="LLM_PROVIDER",
    )
    anthropic_api_key: str | None = Field(default=None, alias="ANTHROPIC_API_KEY")
    anthropic_model: str = Field(
        default="claude-sonnet-4-20250514",
        alias="ANTHROPIC_MODEL",
    )

    openai_compat_base_url: str | None = Field(
        default=None,
        alias="OPENAI_COMPAT_BASE_URL",
    )
    openai_compat_api_key: str | None = Field(
        default=None,
        alias="OPENAI_COMPAT_API_KEY",
    )
    openai_compat_model: str = Field(
        default="llama3.1:8b",
        alias="OPENAI_COMPAT_MODEL",
    )
    openai_compat_fallback_models: str = Field(
        default="",
        alias="OPENAI_COMPAT_FALLBACK_MODELS",
    )

    # Transcription (faster-whisper)
    whisper_model: str = Field(default="base", alias="WHISPER_MODEL")
    whisper_device: str = Field(default="cpu", alias="WHISPER_DEVICE")
    whisper_compute_type: str = Field(default="int8", alias="WHISPER_COMPUTE_TYPE")

    # Optional explicit binary paths
    ffmpeg_path: Path | None = Field(default=None, alias="FFMPEG_PATH")
    ffprobe_path: Path | None = Field(default=None, alias="FFPROBE_PATH")

    # Clipping rules
    min_clip_seconds: float = Field(default=15.0, alias="MIN_CLIP_SECONDS")
    max_clip_seconds: float = Field(default=75.0, alias="MAX_CLIP_SECONDS")
    target_clip_count: int = Field(default=7, alias="TARGET_CLIP_COUNT")
    analysis_max_retries: int = Field(default=2, alias="ANALYSIS_MAX_RETRIES")

    @field_validator("ffmpeg_path", "ffprobe_path", mode="before")
    @classmethod
    def _empty_str_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def openai_compat_fallback_model_list(self) -> list[str]:
        seen: list[str] = []
        for raw in self.openai_compat_fallback_models.split(","):
            item = raw.strip()
            if item and item != self.openai_compat_model and item not in seen:
                seen.append(item)
        return seen


def load_settings() -> PipelineSettings:
    """Load pipeline settings from environment."""
    return PipelineSettings()
