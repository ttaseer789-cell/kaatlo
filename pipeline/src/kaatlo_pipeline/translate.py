"""Timed subtitle cue translation preserving exact cue boundaries and target script integrity."""

from __future__ import annotations

from pydantic import BaseModel, Field

from kaatlo_pipeline.analysis import _call_with_schema_retry, _language_display_name
from kaatlo_pipeline.captions import CaptionCue
from kaatlo_pipeline.providers.base import AIAnalysisValidationError, AnalysisProvider


class _TranslatedCueItem(BaseModel):
    index: int = Field(ge=0)
    text: str = Field(min_length=1, max_length=500)


class _TranslatedCuesPayload(BaseModel):
    cues: list[_TranslatedCueItem] = Field(min_length=1)


_TARGET_SCRIPT_RULES: dict[str, str] = {
    "ur": (
        "Write strictly in standard Urdu script (Perso-Arabic / Nastaliq-compatible Urdu characters). "
        "NEVER use Roman Urdu, English transliteration, or Devanagari."
    ),
    "ar": (
        "Write strictly in natural Modern Standard Arabic script. "
        "NEVER use Latin transliteration or mixed Urdu-only letters when standard Arabic exists."
    ),
    "hi": (
        "Write strictly in Devanagari Hindi script. "
        "NEVER use Hinglish or Latin transliteration."
    ),
    "en": (
        "Write strictly in natural, concise English (Latin script)."
    ),
}

_TRANSLATE_SYSTEM_PROMPT = """You are Kaatlo's multilingual subtitle translator.
Translate each numbered timed caption cue accurately and concisely so it fits short-form vertical video subtitles.

STRICT RULES:
1. Keep the EXACT same number of cues and the EXACT same index for every cue (0..N-1). Do NOT merge or split cues.
2. Preserve meaning, names, and technical terms cleanly without clickbait or added filler.
3. Follow the exact target script rule — NEVER mix scripts or return untranslated source text unless it is a proper noun.
4. Output ONLY valid JSON matching the exact schema: {"cues": [{"index": 0, "text": "..."}]}.
"""


def translate_caption_cues(
    cues: list[CaptionCue],
    source_language: str | None,
    target_language: str,
    provider: AnalysisProvider,
    max_retries: int = 2,
) -> list[CaptionCue]:
    """
    Translate a clip's caption cues into target_language while preserving exact start/end timings.
    """
    if not cues:
        raise ValueError("Cannot translate an empty list of caption cues.")

    target_code = target_language.lower().split("-")[0].strip() or "en"
    source_name = _language_display_name(source_language)
    target_name = _language_display_name(target_code)
    script_rule = _TARGET_SCRIPT_RULES.get(
        target_code,
        f"Write strictly in {target_name} without mixing scripts.",
    )

    numbered_lines = "\n".join(
        f"[{idx}] ({c.start:.2f}s - {c.end:.2f}s) {c.text}"
        for idx, c in enumerate(cues)
    )

    user_prompt = f"""Source language: {source_name} ({(source_language or 'auto').lower()})
Target language: {target_name} ({target_code})
Script rule: {script_rule}

Translate all {len(cues)} caption cues below (keep indices 0 through {len(cues) - 1} unchanged):
{numbered_lines}

Return ONLY JSON:
{{
  "cues": [
    {{"index": 0, "text": "translated subtitle line"}}
  ]
}}"""

    payload, _calls, _retries = _call_with_schema_retry(
        provider=provider,
        system_prompt=_TRANSLATE_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        schema_cls=_TranslatedCuesPayload,
        max_retries=max_retries,
    )

    by_index = {item.index: item.text.strip() for item in payload.cues if item.text.strip()}
    missing = [idx for idx in range(len(cues)) if idx not in by_index]
    if missing:
        raise AIAnalysisValidationError(
            f"Translation response omitted cue index(es): {missing}."
        )

    return [
        CaptionCue(
            start=cue.start,
            end=cue.end,
            text=by_index[idx],
        )
        for idx, cue in enumerate(cues)
    ]
