"""Environment-driven settings for Kaatlo API."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = Field(
        default="development",
        alias="APP_ENV",
    )
    database_url: str = Field(
        default="sqlite:///./kaatlo_dev.db",
        alias="DATABASE_URL",
    )
    redis_url: str | None = Field(default=None, alias="REDIS_URL")

    secret_key: str = Field(
        default="dev-only-change-this-secret-key-before-production",
        alias="SECRET_KEY",
    )
    cookie_secure: bool = Field(default=False, alias="COOKIE_SECURE")
    cookie_samesite: Literal["lax", "strict", "none"] = Field(
        default="lax",
        alias="COOKIE_SAMESITE",
    )
    session_ttl_hours: int = Field(default=72, alias="SESSION_TTL_HOURS")
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
        alias="CORS_ORIGINS",
    )
    frontend_base_url: str = Field(
        default="http://127.0.0.1:5173",
        alias="FRONTEND_BASE_URL",
    )
    app_base_url: str = Field(
        default="",
        alias="APP_BASE_URL",
    )
    public_api_base_url: str = Field(
        default="",
        alias="PUBLIC_API_BASE_URL",
    )

    # Storage: "local" for Docker-free local dev/tests, "s3" for MinIO / S3
    storage_backend: Literal["local", "s3"] = Field(
        default="local",
        alias="STORAGE_BACKEND",
    )
    local_storage_dir: Path = Field(
        default=Path("./local_storage"),
        alias="LOCAL_STORAGE_DIR",
    )
    s3_endpoint_url: str | None = Field(default=None, alias="S3_ENDPOINT_URL")
    s3_public_endpoint_url: str | None = Field(
        default=None,
        alias="S3_PUBLIC_ENDPOINT_URL",
    )
    s3_access_key: str | None = Field(default=None, alias="S3_ACCESS_KEY")
    s3_secret_key: str | None = Field(default=None, alias="S3_SECRET_KEY")
    s3_bucket: str = Field(default="kaatlo-media", alias="S3_BUCKET")
    s3_region: str = Field(default="us-east-1", alias="S3_REGION")

    # Transactional email (SMTP)
    smtp_host: str | None = Field(default=None, alias="SMTP_HOST")
    smtp_port: int = Field(default=587, alias="SMTP_PORT")
    smtp_user: str | None = Field(default=None, alias="SMTP_USER")
    smtp_password: str | None = Field(default=None, alias="SMTP_PASSWORD")
    smtp_from: str = Field(default="noreply@kaatlo.example", alias="SMTP_FROM")

    # Media probing
    ffprobe_path: Path | None = Field(default=None, alias="FFPROBE_PATH")

    # Upload limits (configurable via env)
    free_max_file_bytes: int = Field(
        default=524_288_000,  # 500 MB
        alias="FREE_MAX_FILE_BYTES",
    )
    free_max_duration_seconds: float = Field(
        default=1800.0,  # 30 minutes
        alias="FREE_MAX_DURATION_SECONDS",
    )
    paid_max_file_bytes: int = Field(
        default=5_368_709_120,  # 5 GB
        alias="PAID_MAX_FILE_BYTES",
    )
    paid_max_duration_seconds: float = Field(
        default=10800.0,  # 3 hours
        alias="PAID_MAX_DURATION_SECONDS",
    )
    upload_part_size_bytes: int = Field(
        default=5_242_880,  # 5 MB S3 minimum part size
        alias="UPLOAD_PART_SIZE_BYTES",
    )
    processing_mode: Literal["auto", "inline", "celery"] = Field(
        default="auto",
        alias="PROCESSING_MODE",
    )

    # Payments (Phase 5)
    payment_provider: str = Field(default="unconfigured", alias="PAYMENT_PROVIDER")

    # Bot Protection: Cloudflare Turnstile (Free plan; fail closed when secret missing)
    turnstile_secret_key: str = Field(default="", alias="TURNSTILE_SECRET_KEY")

    # Transactional Email Verification & Support Contact (Brevo HTTP API; fail closed if unconfigured)
    brevo_api_key: str = Field(default="", alias="BREVO_API_KEY")
    brevo_sender_email: str = Field(default="", alias="BREVO_SENDER_EMAIL")
    support_inbox_email: str = Field(default="", alias="SUPPORT_INBOX_EMAIL")

    # Single-origin production SPA serving (optional, e.g. /app/frontend_dist in Docker)
    frontend_dist_dir: Path | None = Field(default=None, alias="FRONTEND_DIST_DIR")
    vite_turnstile_site_key: str = Field(default="", alias="VITE_TURNSTILE_SITE_KEY")
    vite_support_email: str = Field(default="support@kaatlo.com", alias="VITE_SUPPORT_EMAIL")

    @property
    def effective_app_base_url(self) -> str:
        return (self.app_base_url or self.frontend_base_url or "http://localhost:5173").strip().rstrip("/")

    @field_validator("cookie_samesite", "processing_mode", mode="before")
    @classmethod
    def _normalize_enum_setting(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_postgres_url(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        cleaned = value.strip()
        if cleaned.startswith("postgres://"):
            return "postgresql+psycopg://" + cleaned[len("postgres://") :]
        if cleaned.startswith("postgresql://"):
            return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
        return cleaned

    @field_validator("ffprobe_path", "frontend_dist_dir", mode="before")
    @classmethod
    def _empty_str_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
