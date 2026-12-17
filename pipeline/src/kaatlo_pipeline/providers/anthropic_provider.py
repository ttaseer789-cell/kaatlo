"""Default AI analysis provider backed by the Anthropic Claude API."""

from __future__ import annotations

from kaatlo_pipeline.providers.base import AnalysisProvider


class AnthropicProvider(AnalysisProvider):
    """Calls Anthropic Messages API with low temperature for deterministic JSON output."""

    def __init__(self, api_key: str, model: str = "claude-sonnet-4-20250514") -> None:
        self._api_key = api_key
        self._model = model

    @property
    def name(self) -> str:
        return "anthropic"

    @property
    def model(self) -> str:
        return self._model

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        import anthropic

        client = anthropic.Anthropic(api_key=self._api_key)
        response = client.messages.create(
            model=self._model,
            max_tokens=4096,
            temperature=0.1,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        chunks = [
            block.text
            for block in response.content
            if getattr(block, "type", None) == "text"
        ]
        return "\n".join(chunks).strip()
