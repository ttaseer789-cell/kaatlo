"""Optional local/development AI provider for Ollama or any OpenAI-compatible API."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

import httpx

from kaatlo_pipeline.providers.base import AIProviderBusyError, AnalysisProvider

logger = logging.getLogger("kaatlo_pipeline.openai_compat")

DEFAULT_RETRY_DELAYS: tuple[float, ...] = (2.0, 5.0, 10.0, 20.0)


def _is_retryable_status(status_code: int) -> bool:
    return status_code == 429 or 500 <= status_code < 600


class OpenAICompatibleProvider(AnalysisProvider):
    """Calls /chat/completions on an OpenAI-compatible or Ollama endpoint with fallback and backoff."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_seconds: float = 120.0,
        fallback_models: list[str] | None = None,
        retry_delays: tuple[float, ...] = DEFAULT_RETRY_DELAYS,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._active_model = model
        self._fallback_models = [
            m.strip() for m in (fallback_models or []) if m.strip() and m.strip() != model
        ]
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._retry_delays = retry_delays
        self._sleep = sleep_fn

    @property
    def name(self) -> str:
        return "openai_compatible"

    @property
    def model(self) -> str:
        return self._active_model

    def _candidate_models(self) -> list[str]:
        ordered: list[str] = []
        for cand in (self._model, *self._fallback_models):
            if cand and cand not in ordered:
                ordered.append(cand)
        return ordered

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        models = self._candidate_models()
        url = f"{self._base_url}/chat/completions"
        last_status: int | None = None
        last_exc: Exception | None = None
        total_waves = len(self._retry_delays) + 1

        with httpx.Client(timeout=self._timeout) as client:
            for wave_idx in range(total_waves):
                wave_had_retryable_error = False

                for idx, candidate_model in enumerate(models):
                    payload = {
                        "model": candidate_model,
                        "temperature": 0.1,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    }

                    try:
                        resp = client.post(url, json=payload, headers=headers)
                    except (httpx.TimeoutException, httpx.ConnectError) as exc:
                        last_exc = exc
                        wave_had_retryable_error = True
                        logger.warning(
                            "Model %s network/timeout error (%s); trying fallback if available.",
                            candidate_model,
                            type(exc).__name__,
                        )
                        continue

                    if resp.status_code == 200:
                        data = resp.json()
                        choices = data.get("choices") or []
                        if not choices:
                            raise RuntimeError("OpenAI-compatible endpoint returned no choices.")
                        self._active_model = candidate_model
                        return str(choices[0]["message"]["content"]).strip()

                    last_status = resp.status_code
                    if _is_retryable_status(resp.status_code):
                        wave_had_retryable_error = True
                        logger.warning(
                            "Model %s returned HTTP %s (busy/rate-limited); trying next model.",
                            candidate_model,
                            resp.status_code,
                        )
                        continue

                    if resp.status_code == 404 and idx + 1 < len(models):
                        logger.warning(
                            "Model %s returned HTTP 404; advancing to fallback model.",
                            candidate_model,
                        )
                        continue

                    resp.raise_for_status()

                if wave_idx < len(self._retry_delays) and wave_had_retryable_error:
                    delay = self._retry_delays[wave_idx]
                    logger.info(
                        "All candidate models busy (wave %d/%d); backing off for %.1fs.",
                        wave_idx + 1,
                        total_waves,
                        delay,
                    )
                    self._sleep(delay)
                elif not wave_had_retryable_error:
                    break

        raise AIProviderBusyError(
            f"AI service is currently busy across models {', '.join(models)} "
            f"(last HTTP status: {last_status or 'timeout'}).",
            status_code=last_status,
            attempted_models=models,
        ) from last_exc
