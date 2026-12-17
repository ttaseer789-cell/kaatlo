"""Multilingual word-level transcription powered by faster-whisper."""

from __future__ import annotations

import re
import time
import wave
from pathlib import Path

import numpy as np

from kaatlo_pipeline.config import PipelineSettings
from kaatlo_pipeline.models import TranscriptResult, WordTimestamp
from kaatlo_pipeline.segments import build_sentence_units

# Languages with explicit user-facing label support (faster-whisper supports ~99 total).
SUPPORTED_LANGUAGE_LABELS: dict[str, str] = {
    "en": "English",
    "ur": "Urdu",
    "hi": "Hindi",
    "ar": "Arabic",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "tr": "Turkish",
}

LOW_LANGUAGE_CONFIDENCE_THRESHOLD = 0.75
LOW_WORD_CONFIDENCE_THRESHOLD = 0.65
HIGH_CONFIDENCE_MISMATCH_THRESHOLD = 0.60
LOW_SELECTED_CONFIDENCE_THRESHOLD = 0.35

_LATIN_LETTER_RE = re.compile(r"[A-Za-z]")
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_ARABIC_SCRIPT_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
_NON_LATIN_EXPECTED_LANGS = frozenset({"hi", "ur", "ar", "fa", "ps", "sd", "he"})


def _load_wav_as_float32(audio_path: Path) -> np.ndarray | str:
    """Load 16 kHz mono 16-bit PCM WAV directly into float32 numpy array (avoids PyAV version issues)."""
    resolved = Path(audio_path).resolve()
    if resolved.suffix.lower() != ".wav":
        return str(resolved)
    with wave.open(str(resolved), "rb") as wf:
        if wf.getnchannels() != 1 or wf.getsampwidth() != 2 or wf.getframerate() != 16000:
            return str(resolved)
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def _detect_spoken_language(
    model,
    audio_input: np.ndarray | str,
) -> tuple[str | None, float, dict[str, float]]:
    """Run faster-whisper language detection so we never blindly trust user language overrides."""
    if isinstance(audio_input, str):
        from faster_whisper.audio import decode_audio  # type: ignore[import-untyped]

        audio_arr = decode_audio(audio_input, sampling_rate=16000)
    else:
        audio_arr = audio_input

    if audio_arr is None or len(audio_arr) == 0:
        return None, 0.0, {}

    try:
        lang, prob, all_probs = model.detect_language(audio=audio_arr, vad_filter=True)
    except Exception:
        try:
            lang, prob, all_probs = model.detect_language(audio=audio_arr, vad_filter=False)
        except Exception:
            return None, 0.0, {}

    prob_map = {str(code).lower(): float(score) for code, score in (all_probs or [])}
    return str(lang).lower(), round(float(prob), 3), prob_map


def _reconcile_latin_transcript_language(
    detected_lang: str,
    detected_prob: float,
    full_text: str,
    all_probs: dict[str, float],
) -> tuple[str, float]:
    """
    If Whisper tagged non-Latin (e.g. low-confidence 'hi') while decoding a predominantly
    English Latin transcript with zero Devanagari/Arabic characters, report 'en'.
    """
    base = detected_lang.lower().split("-")[0].strip()
    if base not in _NON_LATIN_EXPECTED_LANGS:
        return base, detected_prob

    latin_count = len(_LATIN_LETTER_RE.findall(full_text))
    deva_count = len(_DEVANAGARI_RE.findall(full_text))
    arab_count = len(_ARABIC_SCRIPT_RE.findall(full_text))
    if latin_count >= 5 and deva_count == 0 and arab_count == 0:
        en_prob = max(detected_prob, all_probs.get("en", detected_prob))
        return "en", round(float(en_prob), 3)
    return base, detected_prob


def transcribe_audio(
    audio_path: Path,
    language: str | None = None,
    settings: PipelineSettings | None = None,
) -> TranscriptResult:
    """
    Transcribe WAV audio with faster-whisper, returning word-level timestamps,
    sentence units, detected language, and honest quality warnings.
    """
    from faster_whisper import WhisperModel  # type: ignore[import-untyped]

    cfg = settings or PipelineSettings()
    started = time.perf_counter()

    model = WhisperModel(
        cfg.whisper_model,
        device=cfg.whisper_device,
        compute_type=cfg.whisper_compute_type,
    )

    requested_lang = (
        None
        if (not language or language.lower() == "auto")
        else language.lower().split("-")[0].strip()
    )
    audio_input = _load_wav_as_float32(audio_path)

    # Always run ASR language detection first so we never force a mismatched decoder blindly.
    probed_lang, probed_prob, all_probs = _detect_spoken_language(model, audio_input)
    mismatch_warning: str | None = None

    if requested_lang is None:
        decode_lang = None
    elif probed_lang and requested_lang != probed_lang:
        requested_prob = all_probs.get(requested_lang, 0.0)
        if probed_prob >= HIGH_CONFIDENCE_MISMATCH_THRESHOLD or (
            requested_prob < LOW_SELECTED_CONFIDENCE_THRESHOLD
            and probed_prob > requested_prob * 1.5
        ):
            decode_lang = probed_lang
            mismatch_warning = (
                f"Selected language '{requested_lang}' conflicted with detected speech "
                f"'{probed_lang}' ({probed_prob:.0%} confidence); transcribed using detected "
                f"language '{probed_lang}' to prevent garbled captions."
            )
        else:
            decode_lang = requested_lang
    else:
        decode_lang = requested_lang

    segments_iter, info = model.transcribe(
        audio_input,
        language=decode_lang,
        word_timestamps=True,
        vad_filter=True,
        beam_size=5,
    )

    words: list[WordTimestamp] = []
    for segment in segments_iter:
        if segment.words:
            for w in segment.words:
                cleaned = (w.word or "").strip()
                if not cleaned:
                    continue
                words.append(
                    WordTimestamp(
                        word=cleaned,
                        start=round(max(0.0, float(w.start)), 3),
                        end=round(max(float(w.start) + 0.02, float(w.end)), 3),
                        probability=round(
                            min(1.0, max(0.0, float(getattr(w, "probability", 1.0)))),
                            3,
                        ),
                    )
                )
        elif segment.text and segment.text.strip():
            # Fallback if word timestamps are missing on a segment
            tokens = segment.text.strip().split()
            seg_dur = max(0.05, float(segment.end) - float(segment.start))
            step = seg_dur / max(1, len(tokens))
            for i, tok in enumerate(tokens):
                w_start = float(segment.start) + i * step
                w_end = w_start + step
                words.append(
                    WordTimestamp(
                        word=tok,
                        start=round(w_start, 3),
                        end=round(w_end, 3),
                        probability=0.5,
                    )
                )

    elapsed = round(time.perf_counter() - started, 2)
    sentences = build_sentence_units(words)
    full_text = " ".join(s.text for s in sentences).strip()

    # Persist real detected language & confidence — never overwrite with forced selection
    raw_detected_lang = probed_lang or getattr(info, "language", None) or decode_lang or "unknown"
    raw_detected_prob = (
        probed_prob
        if probed_lang is not None
        else round(float(getattr(info, "language_probability", 0.0)), 3)
    )
    detected_lang, lang_prob = _reconcile_latin_transcript_language(
        raw_detected_lang,
        raw_detected_prob,
        full_text,
        all_probs,
    )
    duration = round(float(getattr(info, "duration", 0.0)), 3)

    warnings: list[str] = []
    if mismatch_warning:
        warnings.append(mismatch_warning)
    if lang_prob < LOW_LANGUAGE_CONFIDENCE_THRESHOLD:
        warnings.append(
            f"Language detection confidence is low ({lang_prob:.0%} for '{detected_lang}'). "
            "Review captions carefully or re-run with an explicit --language flag."
        )
    if words:
        avg_word_prob = sum(w.probability for w in words) / len(words)
        if avg_word_prob < LOW_WORD_CONFIDENCE_THRESHOLD:
            warnings.append(
                f"Average speech recognition confidence is low ({avg_word_prob:.0%}). "
                "Non-English accents, background noise, or overlapping speech may require manual caption edits."
            )
    else:
        warnings.append("No speech was detected in the audio track.")

    return TranscriptResult(
        language=detected_lang,
        language_probability=lang_prob,
        low_confidence_warning=" ".join(warnings) if warnings else None,
        duration_seconds=duration,
        words=words,
        sentences=sentences,
        full_text=full_text,
        model_name=cfg.whisper_model,
        transcription_seconds=elapsed,
    )
