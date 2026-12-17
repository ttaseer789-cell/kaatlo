"""Tests for AI provider honesty, schema validation retry, Value Score, and context-safety auto-fix."""

from __future__ import annotations

import json
import pytest

from kaatlo_pipeline.analysis import analyze_transcript
from kaatlo_pipeline.config import PipelineSettings
from kaatlo_pipeline.models import (
    ContextRiskLevel,
    SentenceUnit,
    TranscriptResult,
    ValueScoreBreakdown,
    WordTimestamp,
)
from kaatlo_pipeline.providers.base import (
    AIAnalysisNotConfiguredError,
    AIAnalysisValidationError,
    AnalysisProvider,
)
from kaatlo_pipeline.providers.factory import get_analysis_provider


class _ScriptedProvider(AnalysisProvider):
    """Test double that plays back scripted model responses in order."""

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls = 0

    @property
    def name(self) -> str:
        return "test_scripted"

    @property
    def model(self) -> str:
        return "test-model"

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        self.calls += 1
        return self._responses.pop(0)


def _sample_transcript() -> TranscriptResult:
    texts = [
        ("Many people say you should never use index funds.", 0.0, 5.0),
        ("They claim picking individual stocks always wins.", 5.2, 10.5),
        ("Actually, that advice is dangerously misleading for beginners.", 10.8, 16.0),
        ("Decades of data show low-cost index funds beat most active managers.", 16.2, 23.0),
        ("That is why starting simple protects your savings.", 23.2, 28.0),
    ]
    sentences = []
    words = []
    for idx, (txt, start, end) in enumerate(texts):
        w = WordTimestamp(word=txt, start=start, end=end, probability=0.95)
        words.append(w)
        sentences.append(
            SentenceUnit(index=idx, text=txt, start=start, end=end, words=[w], avg_probability=0.95)
        )
    return TranscriptResult(
        language="en",
        language_probability=0.99,
        duration_seconds=28.0,
        words=words,
        sentences=sentences,
        full_text=" ".join(t[0] for t in texts),
        model_name="base",
        transcription_seconds=0.5,
    )


def test_unconfigured_provider_raises_honest_error():
    settings = PipelineSettings(
        LLM_PROVIDER="anthropic",
        ANTHROPIC_API_KEY="",
        _env_file=None,
    )
    with pytest.raises(AIAnalysisNotConfiguredError) as exc_info:
        get_analysis_provider(settings)
    assert "AI analysis is not configured" in str(exc_info.value)
    assert "ANTHROPIC_API_KEY" in exc_info.value.setup_instructions
    assert "OPENAI_COMPAT_BASE_URL" in exc_info.value.setup_instructions


def test_value_score_is_deterministic_weighted_average():
    scores = ValueScoreBreakdown(
        standalone_clarity=100,
        thought_completeness=80,
        honest_hook=70,
        usefulness=90,
        storytelling=60,
        conversational_flow=80,
    )
    # 0.22*100 + 0.22*80 + 0.14*70 + 0.20*90 + 0.12*60 + 0.10*80 = 82.6
    assert scores.weighted_value_score == 82.6


def test_schema_retry_recovers_and_context_safety_auto_fixes():
    transcript = _sample_transcript()

    invalid_json = "Here is my response: {not valid json"
    valid_ranking = json.dumps(
        {
            "clips": [
                {
                    "title": "Why people doubt index funds",
                    "sentence_start_idx": 0,
                    "sentence_end_idx": 1,
                    "scores": {
                        "standalone_clarity": 70,
                        "thought_completeness": 65,
                        "honest_hook": 75,
                        "usefulness": 60,
                        "storytelling": 65,
                        "conversational_flow": 80,
                    },
                    "selection_reason": "Introduces a common investing claim.",
                    "key_takeaway": "Check the evidence before picking stocks.",
                }
            ]
        }
    )
    context_check = json.dumps(
        {
            "checks": [
                {
                    "clip_id": "clip-01",
                    "context_risk": "high",
                    "reason": "The speaker immediately rejects this claim in sentences 2-3.",
                    "suggested_fix": "Extend end to sentence 3 to include the speaker's rebuttal.",
                    "suggested_sentence_start_idx": 0,
                    "suggested_sentence_end_idx": 3,
                }
            ]
        }
    )

    provider = _ScriptedProvider([invalid_json, valid_ranking, context_check])
    settings = PipelineSettings(MAX_CLIP_SECONDS=60.0, ANALYSIS_MAX_RETRIES=2, _env_file=None)

    result = analyze_transcript(transcript, provider=provider, settings=settings)

    assert result.schema_retries == 1
    assert result.llm_calls == 3
    assert len(result.clips) == 1

    clip = result.clips[0]
    # Auto-fix expanded end from sentence 1 -> sentence 3 to include rebuttal!
    assert clip.sentence_start_idx == 0
    assert clip.sentence_end_idx == 3
    assert clip.end == 23.0
    assert clip.context_safety is not None
    assert clip.context_safety.auto_fix_applied is True
    # Transparency rule: never silently hides risk; downgrades high -> low with explicit note
    assert clip.context_safety.context_risk == ContextRiskLevel.LOW
    assert "Auto-expanded" in clip.context_safety.reason


def test_context_safety_keeps_high_risk_warning_when_fix_exceeds_max_duration():
    transcript = _sample_transcript()
    valid_ranking = json.dumps(
        {
            "clips": [
                {
                    "title": "Short opening",
                    "sentence_start_idx": 0,
                    "sentence_end_idx": 1,
                    "scores": {
                        "standalone_clarity": 60,
                        "thought_completeness": 55,
                        "honest_hook": 70,
                        "usefulness": 60,
                        "storytelling": 60,
                        "conversational_flow": 75,
                    },
                    "selection_reason": "Opening claim about index funds.",
                }
            ]
        }
    )
    context_check = json.dumps(
        {
            "checks": [
                {
                    "clip_id": "clip-01",
                    "context_risk": "high",
                    "reason": "Rebuttal comes later and makes the clip too long.",
                    "suggested_fix": "Extend to sentence 4.",
                    "suggested_sentence_start_idx": 0,
                    "suggested_sentence_end_idx": 4,
                }
            ]
        }
    )

    provider = _ScriptedProvider([valid_ranking, context_check])
    # Max clip duration 15s -> extending to sentence 4 (28s) exceeds limit
    settings = PipelineSettings(MAX_CLIP_SECONDS=15.0, _env_file=None)
    result = analyze_transcript(transcript, provider=provider, settings=settings)

    clip = result.clips[0]
    assert clip.sentence_end_idx == 1
    assert clip.context_safety is not None
    assert clip.context_safety.auto_fix_applied is False
    assert clip.context_safety.context_risk == ContextRiskLevel.HIGH
    assert clip.context_safety.badge_label == "Needs attention"


def test_exhausted_retries_raises_validation_error():
    transcript = _sample_transcript()
    provider = _ScriptedProvider(["bad", "still bad", "nope"])
    settings = PipelineSettings(ANALYSIS_MAX_RETRIES=2, _env_file=None)

    with pytest.raises(AIAnalysisValidationError):
        analyze_transcript(transcript, provider=provider, settings=settings)


def test_openai_compat_switches_to_fallback_on_503_and_429(monkeypatch):
    from kaatlo_pipeline.providers.openai_compat_provider import OpenAICompatibleProvider

    attempted: list[str] = []

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict) -> None:
            self.status_code = status_code
            self._payload = payload

        def json(self) -> dict:
            return self._payload

        def raise_for_status(self) -> None:
            raise AssertionError(f"Unexpected raise_for_status for {self.status_code}")

    class _FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def post(self, url, json=None, headers=None):
            model = json["model"]
            attempted.append(model)
            if model == "primary-model":
                return _FakeResp(503, {"error": {"message": "busy"}})
            if model == "fallback-429":
                return _FakeResp(429, {"error": {"message": "rate limited"}})
            return _FakeResp(200, {"choices": [{"message": {"content": '{"ok": true}'}}]})

    monkeypatch.setattr(
        "kaatlo_pipeline.providers.openai_compat_provider.httpx.Client",
        _FakeClient,
    )
    sleeps: list[float] = []
    provider = OpenAICompatibleProvider(
        base_url="https://example.invalid/v1",
        model="primary-model",
        api_key="test-key",
        fallback_models=["fallback-429", "fallback-ok"],
        sleep_fn=sleeps.append,
    )

    out = provider.complete_json("sys", "user")
    assert out == '{"ok": true}'
    assert attempted == ["primary-model", "fallback-429", "fallback-ok"]
    assert provider.model == "fallback-ok"
    assert sleeps == []


def test_openai_compat_backoff_waves_and_raises_busy_error(monkeypatch):
    from kaatlo_pipeline.providers.base import AIProviderBusyError
    from kaatlo_pipeline.providers.openai_compat_provider import OpenAICompatibleProvider

    class _BusyResp:
        status_code = 503

        def json(self) -> dict:
            return {}

        def raise_for_status(self) -> None:
            raise AssertionError("Should retry 503 before failing with AIProviderBusyError")

    calls: list[str] = []

    class _FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def post(self, url, json=None, headers=None):
            calls.append(json["model"])
            return _BusyResp()

    monkeypatch.setattr(
        "kaatlo_pipeline.providers.openai_compat_provider.httpx.Client",
        _FakeClient,
    )
    sleeps: list[float] = []
    provider = OpenAICompatibleProvider(
        base_url="https://example.invalid/v1",
        model="m-primary",
        fallback_models=["m-fallback"],
        retry_delays=(2.0, 5.0, 10.0, 20.0),
        sleep_fn=sleeps.append,
    )

    with pytest.raises(AIProviderBusyError) as exc_info:
        provider.complete_json("sys", "user")

    assert sleeps == [2.0, 5.0, 10.0, 20.0]
    assert len(calls) == 10  # 5 waves x 2 models
    assert exc_info.value.status_code == 503
    assert exc_info.value.attempted_models == ["m-primary", "m-fallback"]


def test_analysis_prompts_require_same_language_and_no_mixed_scripts():
    captured_prompts: list[tuple[str, str]] = []

    ranking_json = json.dumps(
        {
            "clips": [
                {
                    "title": "موضوع کی بنیادی خصوصیات سمجھیں",
                    "sentence_start_idx": 0,
                    "sentence_end_idx": 1,
                    "scores": {
                        "standalone_clarity": 85,
                        "thought_completeness": 88,
                        "honest_hook": 80,
                        "usefulness": 90,
                        "storytelling": 78,
                        "conversational_flow": 82,
                    },
                    "selection_reason": "مکمل اور واضح وضاحت موجود ہے۔",
                    "key_takeaway": "بنیادی نکات پر توجہ دیں۔",
                }
            ]
        }
    )
    safety_json = json.dumps(
        {
            "checks": [
                {
                    "clip_id": "clip-01",
                    "context_risk": "none",
                    "reason": "سیاق و سباق مکمل طور پر محفوظ ہے۔",
                    "suggested_fix": None,
                    "suggested_sentence_start_idx": None,
                    "suggested_sentence_end_idx": None,
                }
            ]
        }
    )

    class _CapturingProvider(AnalysisProvider):
        def __init__(self):
            self._responses = [ranking_json, safety_json]

        @property
        def name(self) -> str:
            return "capture"

        @property
        def model(self) -> str:
            return "capture-model"

        def complete_json(self, system_prompt: str, user_prompt: str) -> str:
            captured_prompts.append((system_prompt, user_prompt))
            return self._responses.pop(0)

    ur_sentences = [
        SentenceUnit(
            index=0,
            text="موضوع کی بنیادی خصوصیات سمجھنا ضروری ہے۔",
            start=0.0,
            end=3.0,
            words=[],
            avg_probability=0.92,
        ),
        SentenceUnit(
            index=1,
            text="یہ اصول ہر جگہ کام آتے ہیں۔",
            start=3.1,
            end=6.0,
            words=[],
            avg_probability=0.92,
        ),
    ]
    ur_transcript = TranscriptResult(
        language="ur",
        language_probability=0.93,
        duration_seconds=6.0,
        words=[],
        sentences=ur_sentences,
        full_text="موضوع کی بنیادی خصوصیات سمجھنا ضروری ہے۔ یہ اصول ہر جگہ کام آتے ہیں۔",
        model_name="base",
        transcription_seconds=0.5,
    )

    result = analyze_transcript(ur_transcript, _CapturingProvider(), PipelineSettings(_env_file=None))
    assert len(result.clips) == 1
    assert len(captured_prompts) == 2

    rank_sys, rank_usr = captured_prompts[0]
    ctx_sys, ctx_usr = captured_prompts[1]
    assert "NEVER mix scripts" in rank_sys
    assert "Urdu (ur" in rank_usr
    assert "in Urdu ONLY" in rank_usr
    assert "without mixing scripts" in ctx_sys
    assert "Urdu (ur)" in ctx_usr
    assert "in Urdu ONLY" in ctx_usr
