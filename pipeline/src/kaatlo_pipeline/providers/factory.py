"""Provider factory with honest 'not configured' diagnostics."""

from __future__ import annotations

from kaatlo_pipeline.config import PipelineSettings
from kaatlo_pipeline.providers.anthropic_provider import AnthropicProvider
from kaatlo_pipeline.providers.base import AIAnalysisNotConfiguredError, AnalysisProvider
from kaatlo_pipeline.providers.openai_compat_provider import OpenAICompatibleProvider

SETUP_INSTRUCTIONS = """AI analysis is not configured. Kaatlo will never fabricate clip rankings or context-safety flags.

To enable AI clip ranking and context-safety verification, choose ONE option in your .env file:

Option 1 — Anthropic Claude API (Default):
  LLM_PROVIDER=anthropic
  ANTHROPIC_API_KEY=sk-ant-...
  ANTHROPIC_MODEL=claude-sonnet-4-20250514

Option 2 — Local LLM via Ollama / OpenAI-compatible endpoint:
  LLM_PROVIDER=openai_compatible
  OPENAI_COMPAT_BASE_URL=http://localhost:11434/v1
  OPENAI_COMPAT_MODEL=llama3.1:8b
  # OPENAI_COMPAT_API_KEY= (optional for local Ollama)
"""


def get_analysis_provider(settings: PipelineSettings) -> AnalysisProvider:
    """Resolve the configured AI provider or raise AIAnalysisNotConfiguredError."""
    provider_name = settings.llm_provider.lower()

    if provider_name == "anthropic":
        api_key = (settings.anthropic_api_key or "").strip()
        if not api_key:
            raise AIAnalysisNotConfiguredError(
                "AI analysis is not configured (ANTHROPIC_API_KEY is missing).",
                setup_instructions=SETUP_INSTRUCTIONS,
            )
        return AnthropicProvider(api_key=api_key, model=settings.anthropic_model)

    if provider_name in ("openai_compatible", "ollama"):
        base_url = (settings.openai_compat_base_url or "").strip()
        if not base_url:
            raise AIAnalysisNotConfiguredError(
                "AI analysis is not configured (OPENAI_COMPAT_BASE_URL is missing).",
                setup_instructions=SETUP_INSTRUCTIONS,
            )
        return OpenAICompatibleProvider(
            base_url=base_url,
            model=settings.openai_compat_model,
            api_key=(settings.openai_compat_api_key or "").strip() or None,
            fallback_models=settings.openai_compat_fallback_model_list,
        )

    raise AIAnalysisNotConfiguredError(
        f"Unsupported LLM_PROVIDER '{settings.llm_provider}'.",
        setup_instructions=SETUP_INSTRUCTIONS,
    )
