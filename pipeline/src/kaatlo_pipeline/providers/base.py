"""AI analysis provider interface and provider-level exceptions."""

from __future__ import annotations

from abc import ABC, abstractmethod


class AIAnalysisNotConfiguredError(RuntimeError):
    """Raised honestly when no LLM provider credentials or endpoint are configured."""

    def __init__(self, message: str, setup_instructions: str) -> None:
        super().__init__(message)
        self.setup_instructions = setup_instructions


class AIAnalysisValidationError(RuntimeError):
    """Raised when the LLM fails to produce schema-valid JSON after all retries."""


class AIProviderBusyError(RuntimeError):
    """Raised when primary and fallback AI models remain temporarily unavailable (429/5xx)."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        attempted_models: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.attempted_models = attempted_models or []


class AnalysisProvider(ABC):
    """Pluggable interface for transcript analysis and context-safety verification."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Short provider identifier (e.g., 'anthropic', 'openai_compatible')."""

    @property
    @abstractmethod
    def model(self) -> str:
        """Model name used for analysis."""

    @abstractmethod
    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        """Send prompts and return raw JSON text from the underlying model."""
