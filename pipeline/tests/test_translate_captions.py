"""Tests for timed subtitle cue translation across Urdu, Arabic, Hindi, and English."""

from __future__ import annotations

import json

from kaatlo_pipeline.captions import CaptionCue
from kaatlo_pipeline.providers.base import AnalysisProvider
from kaatlo_pipeline.translate import translate_caption_cues


class _ScriptedTranslateProvider(AnalysisProvider):
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.prompts: list[tuple[str, str]] = []

    @property
    def name(self) -> str:
        return "test_translate"

    @property
    def model(self) -> str:
        return "test-model"

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        self.prompts.append((system_prompt, user_prompt))
        return self._responses.pop(0)


def test_translate_caption_cues_preserves_exact_timings_and_recovers_malformed_json():
    source_cues = [
        CaptionCue(start=0.0, end=1.48, text="So, these are the disadvantages of"),
        CaptionCue(start=1.48, end=2.18, text="choosing computer science."),
    ]
    valid_json = json.dumps(
        {
            "cues": [
                {"index": 0, "text": "تو یہ کمپیوٹر سائنس منتخب کرنے کے"},
                {"index": 1, "text": "نقصانات ہیں۔"},
            ]
        }
    )
    provider = _ScriptedTranslateProvider(["not valid json", valid_json])

    translated = translate_caption_cues(
        cues=source_cues,
        source_language="en",
        target_language="ur",
        provider=provider,
        max_retries=2,
    )

    assert len(translated) == 2
    assert translated[0].start == 0.0
    assert translated[0].end == 1.48
    assert translated[0].text == "تو یہ کمپیوٹر سائنس منتخب کرنے کے"
    assert translated[1].start == 1.48
    assert translated[1].end == 2.18
    assert translated[1].text == "نقصانات ہیں۔"
    assert "Urdu (ur)" in provider.prompts[0][1]
    assert "standard Urdu script" in provider.prompts[0][1]


def test_translate_caption_cues_enforces_arabic_and_hindi_scripts():
    cues = [CaptionCue(start=0.0, end=2.0, text="Welcome to this lesson.")]

    ar_provider = _ScriptedTranslateProvider(
        [json.dumps({"cues": [{"index": 0, "text": "مرحبًا بكم في هذا الدرس."}]})]
    )
    ar_out = translate_caption_cues(cues, "en", "ar", ar_provider)
    assert ar_out[0].text == "مرحبًا بكم في هذا الدرس."
    assert "Modern Standard Arabic script" in ar_provider.prompts[0][1]

    hi_provider = _ScriptedTranslateProvider(
        [json.dumps({"cues": [{"index": 0, "text": "इस पाठ में आपका स्वागत है।"}]})]
    )
    hi_out = translate_caption_cues(cues, "en", "hi", hi_provider)
    assert hi_out[0].text == "इस पाठ में आपका स्वागत है।"
    assert "Devanagari Hindi script" in hi_provider.prompts[0][1]
