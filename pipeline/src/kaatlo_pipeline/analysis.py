"""Value-first AI clip selection, ranking, and context-safety verification."""

from __future__ import annotations

import json
import re
from typing import TypeVar

from pydantic import BaseModel, Field, ValidationError

from kaatlo_pipeline.config import PipelineSettings
from kaatlo_pipeline.models import (
    AnalysisResult,
    ClipCandidate,
    ContextRiskLevel,
    ContextSafetyResult,
    SentenceUnit,
    TranscriptResult,
    ValueScoreBreakdown,
)
from kaatlo_pipeline.providers.base import AIAnalysisValidationError, AnalysisProvider
from kaatlo_pipeline.transcribe import SUPPORTED_LANGUAGE_LABELS

_SchemaT = TypeVar("_SchemaT", bound=BaseModel)


def _language_display_name(code: str | None) -> str:
    base = (code or "en").lower().split("-")[0].strip() or "en"
    return SUPPORTED_LANGUAGE_LABELS.get(base, base.upper())


# --- Internal strict schemas expected from the LLM ---


class _LLMRankedCandidate(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    sentence_start_idx: int = Field(ge=0)
    sentence_end_idx: int = Field(ge=0)
    scores: ValueScoreBreakdown
    selection_reason: str = Field(min_length=10, max_length=260)
    key_takeaway: str | None = Field(default=None, max_length=220)


class _LLMCandidateSelectionPayload(BaseModel):
    clips: list[_LLMRankedCandidate] = Field(min_length=1, max_length=12)


class _LLMContextSafetyItem(BaseModel):
    clip_id: str
    context_risk: ContextRiskLevel
    reason: str = Field(min_length=5, max_length=320)
    suggested_fix: str | None = Field(default=None, max_length=240)
    suggested_sentence_start_idx: int | None = Field(default=None, ge=0)
    suggested_sentence_end_idx: int | None = Field(default=None, ge=0)


class _LLMContextSafetyPayload(BaseModel):
    checks: list[_LLMContextSafetyItem] = Field(min_length=1)


# --- Prompt builders ---

_RANKING_SYSTEM_PROMPT = """You are Kaatlo's impact-first editorial analyst.
Your mission: select short vertical video clips that keep the FULL MEANING of the speaker.

STRICT PRINCIPLES:
1. Rank strictly by VALUE, CLARITY, and COMPLETENESS — NEVER by virality, outrage, or clickbait.
2. Every clip MUST start and end on complete sentence indices (never mid-sentence or mid-thought).
3. Never pick a clip that quotes an idea the speaker is about to reject without including the rejection.
4. Keep each clip honest, useful, and understandable on its own.
5. Write title, selection_reason, and key_takeaway strictly in the transcript's detected language — NEVER mix scripts (e.g. do not mix Urdu and Arabic scripts, or Arabic and English inside the same field).
6. Output ONLY valid JSON matching the exact requested schema — no markdown fences, no commentary.
"""

_CONTEXT_SYSTEM_PROMPT = """You are Kaatlo's context-safety reviewer.
Your job is to protect both the speaker and the audience from misleading out-of-context clips.

Inspect the sentences BEFORE and AFTER each candidate clip and flag:
- 'high': Clip misrepresents the speaker, omits a crucial rebuttal/condition right before or after, or starts mid-argument.
- 'low': Clip is mostly accurate, but minor context or setup right before/after would make it clearer.
- 'none': Clip is completely self-contained and faithfully represents the speaker's intent.

If expanding the start or end sentence indices fixes the context risk, provide suggested_sentence_start_idx and suggested_sentence_end_idx and explain in suggested_fix.
Write reason and suggested_fix strictly in the transcript's detected language without mixing scripts.
Output ONLY valid JSON matching the exact requested schema.
"""


def _extract_json_block(raw_text: str) -> str:
    """Strip optional markdown code fences if a model wraps JSON."""
    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()
    # Fallback: locate outermost JSON object
    first = text.find("{")
    last = text.rfind("}")
    if first != -1 and last != -1 and last > first:
        return text[first : last + 1]
    return text


def _call_with_schema_retry(
    provider: AnalysisProvider,
    system_prompt: str,
    user_prompt: str,
    schema_cls: type[_SchemaT],
    max_retries: int,
) -> tuple[_SchemaT, int, int]:
    """Call provider, validate JSON with Pydantic, and retry with error feedback."""
    calls = 0
    retries = 0
    current_prompt = user_prompt
    last_error = ""

    for attempt in range(max_retries + 1):
        calls += 1
        raw = provider.complete_json(system_prompt, current_prompt)
        cleaned = _extract_json_block(raw)
        try:
            data = json.loads(cleaned)
            parsed = schema_cls.model_validate(data)
            return parsed, calls, retries
        except (json.JSONDecodeError, ValidationError) as exc:
            last_error = str(exc)
            if attempt >= max_retries:
                break
            retries += 1
            current_prompt = (
                f"{user_prompt}\n\n"
                "YOUR PREVIOUS RESPONSE FAILED SCHEMA VALIDATION.\n"
                f"Validation error:\n{last_error}\n\n"
                "Return ONLY valid JSON conforming strictly to the schema."
            )

    raise AIAnalysisValidationError(
        f"Provider '{provider.name}' ({provider.model}) returned invalid JSON after "
        f"{max_retries + 1} attempts. Last error: {last_error}"
    )


def _format_indexed_transcript(sentences: list[SentenceUnit]) -> str:
    lines = []
    for s in sentences:
        lines.append(f"[{s.index}] ({s.start:.2f}s - {s.end:.2f}s) {s.text}")
    return "\n".join(lines)


def _build_ranking_user_prompt(
    transcript: TranscriptResult,
    min_clip_seconds: float,
    max_clip_seconds: float,
    target_clip_count: int,
) -> str:
    # Adjust target count reasonably for very short videos
    effective_target = target_clip_count
    if transcript.duration_seconds < 120:
        effective_target = max(1, min(target_clip_count, int(transcript.duration_seconds // 15) or 1))
    effective_min = min(min_clip_seconds, max(4.0, transcript.duration_seconds * 0.4))

    lang_name = _language_display_name(transcript.language)
    return f"""Detected transcript language: {lang_name} ({transcript.language}, confidence: {transcript.language_probability:.2f})
Output language requirement: Write title, selection_reason, and key_takeaway in {lang_name} ONLY (no mixed scripts).
Total video duration: {transcript.duration_seconds:.1f}s
Target clip count: {effective_target} (up to 10; return fewer if the video has fewer distinct complete moments)
Desired clip length: between {effective_min:.0f}s and {max_clip_seconds:.0f}s

Indexed sentences:
{_format_indexed_transcript(transcript.sentences)}

Return JSON with this exact structure:
{{
  "clips": [
    {{
      "title": "Clear, honest, non-clickbait title",
      "sentence_start_idx": 0,
      "sentence_end_idx": 4,
      "scores": {{
        "standalone_clarity": 85,
        "thought_completeness": 90,
        "honest_hook": 78,
        "usefulness": 88,
        "storytelling": 75,
        "conversational_flow": 84
      }},
      "selection_reason": "One concise sentence explaining why this moment is valuable and complete.",
      "key_takeaway": "Optional one-line takeaway for students/viewers."
    }}
  ]
}}"""


def _build_context_user_prompt(
    sentences: list[SentenceUnit],
    candidates: list[ClipCandidate],
    language: str = "en",
    context_window_sentences: int = 4,
) -> str:
    blocks: list[str] = []
    max_idx = len(sentences) - 1

    for clip in candidates:
        before_start = max(0, clip.sentence_start_idx - context_window_sentences)
        after_end = min(max_idx, clip.sentence_end_idx + context_window_sentences)

        before_lines = [
            f"  [{s.index}] ({s.start:.2f}s-{s.end:.2f}s) {s.text}"
            for s in sentences[before_start : clip.sentence_start_idx]
        ]
        clip_lines = [
            f"  [{s.index}] ({s.start:.2f}s-{s.end:.2f}s) {s.text}"
            for s in sentences[clip.sentence_start_idx : clip.sentence_end_idx + 1]
        ]
        after_lines = [
            f"  [{s.index}] ({s.start:.2f}s-{s.end:.2f}s) {s.text}"
            for s in sentences[clip.sentence_end_idx + 1 : after_end + 1]
        ]

        blocks.append(
            f"CLIP {clip.id} (sentences {clip.sentence_start_idx}..{clip.sentence_end_idx}, "
            f"{clip.start:.2f}s-{clip.end:.2f}s):\n"
            f"BEFORE:\n{chr(10).join(before_lines) or '  (start of video)'}\n"
            f"INSIDE CLIP:\n{chr(10).join(clip_lines)}\n"
            f"AFTER:\n{chr(10).join(after_lines) or '  (end of video)'}"
        )

    joined = "\n\n---\n\n".join(blocks)
    lang_name = _language_display_name(language)
    return f"""Detected transcript language: {lang_name} ({language})
Write reason and suggested_fix in {lang_name} ONLY (no mixed scripts).
Review each candidate clip against its BEFORE and AFTER context.

{joined}

Return JSON with this exact structure:
{{
  "checks": [
    {{
      "clip_id": "clip-01",
      "context_risk": "none | low | high",
      "reason": "Short plain-language explanation of whether context is preserved or at risk.",
      "suggested_fix": "Optional plain-language fix, e.g. 'Extend end to sentence 7 to include the rebuttal'",
      "suggested_sentence_start_idx": null,
      "suggested_sentence_end_idx": null
    }}
  ]
}}"""


def analyze_transcript(
    transcript: TranscriptResult,
    provider: AnalysisProvider,
    settings: PipelineSettings | None = None,
) -> AnalysisResult:
    """
    Run Kaatlo's two-stage AI analysis:
    1. Sentence-aligned candidate selection & Value Score ranking.
    2. Surrounding-context safety check with automatic safe boundary fix.
    """
    if not transcript.sentences:
        raise ValueError("Cannot analyze an empty transcript with zero sentences.")

    cfg = settings or PipelineSettings()
    sentences = transcript.sentences
    max_idx = len(sentences) - 1

    # Stage 1: Candidate selection & value rubric scoring
    ranking_prompt = _build_ranking_user_prompt(
        transcript=transcript,
        min_clip_seconds=cfg.min_clip_seconds,
        max_clip_seconds=cfg.max_clip_seconds,
        target_clip_count=cfg.target_clip_count,
    )
    ranking_payload, calls_1, retries_1 = _call_with_schema_retry(
        provider=provider,
        system_prompt=_RANKING_SYSTEM_PROMPT,
        user_prompt=ranking_prompt,
        schema_cls=_LLMCandidateSelectionPayload,
        max_retries=cfg.analysis_max_retries,
    )

    candidates: list[ClipCandidate] = []
    seen_spans: set[tuple[int, int]] = set()

    for idx, item in enumerate(ranking_payload.clips, start=1):
        s_idx = max(0, min(item.sentence_start_idx, max_idx))
        e_idx = max(s_idx, min(item.sentence_end_idx, max_idx))
        if (s_idx, e_idx) in seen_spans:
            continue
        seen_spans.add((s_idx, e_idx))

        start_sec = sentences[s_idx].start
        end_sec = sentences[e_idx].end
        if end_sec <= start_sec:
            continue

        excerpt = " ".join(s.text for s in sentences[s_idx : e_idx + 1]).strip()
        candidates.append(
            ClipCandidate(
                id=f"clip-{idx:02d}",
                title=item.title.strip(),
                start=start_sec,
                end=end_sec,
                sentence_start_idx=s_idx,
                sentence_end_idx=e_idx,
                source_mode="ai_ranked",
                scores=item.scores,
                value_score=item.scores.weighted_value_score,
                selection_reason=item.selection_reason.strip(),
                key_takeaway=item.key_takeaway.strip() if item.key_takeaway else None,
                transcript_excerpt=excerpt,
            )
        )

    if not candidates:
        raise AIAnalysisValidationError("LLM returned no valid non-empty sentence spans.")

    # Stage 2: Context-safety check against surrounding transcript
    context_prompt = _build_context_user_prompt(
        sentences,
        candidates,
        language=transcript.language,
    )
    safety_payload, calls_2, retries_2 = _call_with_schema_retry(
        provider=provider,
        system_prompt=_CONTEXT_SYSTEM_PROMPT,
        user_prompt=context_prompt,
        schema_cls=_LLMContextSafetyPayload,
        max_retries=cfg.analysis_max_retries,
    )

    checks_by_id = {c.clip_id: c for c in safety_payload.checks}

    for clip in candidates:
        check = checks_by_id.get(clip.id)
        if not check:
            # Never silently assume safe if the model omitted a clip from its check!
            clip.context_safety = ContextSafetyResult(
                context_risk=ContextRiskLevel.LOW,
                reason="Context-safety review did not return an explicit verdict for this clip; review before publishing.",
                suggested_fix="Listen to the 10 seconds before and after this clip to confirm full meaning.",
                auto_fix_applied=False,
            )
            continue

        auto_fixed = False
        if check.context_risk in (ContextRiskLevel.LOW, ContextRiskLevel.HIGH):
            new_s = (
                max(0, min(check.suggested_sentence_start_idx, max_idx))
                if check.suggested_sentence_start_idx is not None
                else clip.sentence_start_idx
            )
            new_e = (
                max(new_s, min(check.suggested_sentence_end_idx, max_idx))
                if check.suggested_sentence_end_idx is not None
                else clip.sentence_end_idx
            )
            if (new_s, new_e) != (clip.sentence_start_idx, clip.sentence_end_idx):
                proposed_start = sentences[new_s].start
                proposed_end = sentences[new_e].end
                proposed_dur = proposed_end - proposed_start
                if proposed_dur <= cfg.max_clip_seconds and proposed_end > proposed_start:
                    # Apply the suggested fix automatically within length limits
                    clip.sentence_start_idx = new_s
                    clip.sentence_end_idx = new_e
                    clip.start = proposed_start
                    clip.end = proposed_end
                    clip.transcript_excerpt = " ".join(
                        s.text for s in sentences[new_s : new_e + 1]
                    ).strip()
                    auto_fixed = True

        # Transparency rule: keep the original risk & reason visible even when auto-fixed
        # (if auto-fixed from high -> downgrade risk to low with transparent note, never hide).
        final_risk = check.context_risk
        final_reason = check.reason.strip()
        if auto_fixed:
            final_reason = (
                f"Auto-expanded boundaries to preserve context ({check.suggested_fix or 'expanded range'}). "
                f"Original note: {final_reason}"
            )
            if final_risk == ContextRiskLevel.HIGH:
                final_risk = ContextRiskLevel.LOW

        clip.context_safety = ContextSafetyResult(
            context_risk=final_risk,
            reason=final_reason,
            suggested_fix=check.suggested_fix,
            suggested_sentence_start_idx=check.suggested_sentence_start_idx,
            suggested_sentence_end_idx=check.suggested_sentence_end_idx,
            auto_fix_applied=auto_fixed,
        )

    # Sort descending by deterministic weighted Value Score (never virality)
    candidates.sort(key=lambda c: c.value_score or 0.0, reverse=True)

    return AnalysisResult(
        provider=provider.name,
        model=provider.model,
        clips=candidates,
        llm_calls=calls_1 + calls_2,
        schema_retries=retries_1 + retries_2,
    )
