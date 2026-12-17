"""Sentence and thought-boundary segmentation aligned to word-level timestamps."""

from __future__ import annotations

import re

from kaatlo_pipeline.models import SentenceUnit, WordTimestamp

# Sentence-ending punctuation across Latin, Urdu/Arabic, Devanagari, and CJK scripts.
_SENTENCE_END_RE = re.compile(r"[.!?۔؟।。？！]+[\"'”’)\]]*$")

# Pause threshold (seconds) to close a spoken thought when Whisper omits punctuation.
_PAUSE_SPLIT_SECONDS = 1.15

# Soft ceiling on words per spoken unit if speech runs on without punctuation.
_MAX_UNPUNCTUATED_WORDS = 28


def _ends_sentence(word_text: str) -> bool:
    stripped = word_text.strip()
    if not stripped:
        return False
    # Avoid breaking on common abbreviations like "Dr.", "Mr.", "e.g."
    if stripped.lower() in {"mr.", "mrs.", "ms.", "dr.", "prof.", "e.g.", "i.e.", "vs."}:
        return False
    return bool(_SENTENCE_END_RE.search(stripped))


def _join_words(words: list[WordTimestamp]) -> str:
    joined = " ".join(w.word.strip() for w in words if w.word.strip())
    # Remove stray space before punctuation
    joined = re.sub(r"\s+([.,!?;:۔؟،।])", r"\1", joined)
    return joined.strip()


def build_sentence_units(
    words: list[WordTimestamp],
    pause_split_seconds: float = _PAUSE_SPLIT_SECONDS,
) -> list[SentenceUnit]:
    """Group word-level timestamps into complete sentence/thought units."""
    if not words:
        return []

    sentences: list[SentenceUnit] = []
    buffer: list[WordTimestamp] = []

    def flush() -> None:
        if not buffer:
            return
        text = _join_words(buffer)
        if not text:
            buffer.clear()
            return
        avg_prob = sum(w.probability for w in buffer) / len(buffer)
        sentences.append(
            SentenceUnit(
                index=len(sentences),
                text=text,
                start=round(buffer[0].start, 3),
                end=round(max(buffer[-1].end, buffer[0].start + 0.05), 3),
                words=list(buffer),
                avg_probability=round(avg_prob, 3),
            )
        )
        buffer.clear()

    for idx, word in enumerate(words):
        if buffer:
            gap = word.start - buffer[-1].end
            if gap >= pause_split_seconds:
                flush()

        buffer.append(word)

        if _ends_sentence(word.word):
            flush()
        elif len(buffer) >= _MAX_UNPUNCTUATED_WORDS:
            # Look for a minor pause (>= 0.35s) before next word to split cleanly.
            next_word = words[idx + 1] if idx + 1 < len(words) else None
            if next_word and (next_word.start - word.end) >= 0.35:
                flush()

    flush()
    return sentences


def snap_range_to_sentence_boundaries(
    sentences: list[SentenceUnit],
    requested_start: float,
    requested_end: float,
    min_duration: float = 5.0,
    max_duration: float = 90.0,
) -> tuple[int, int, float, float]:
    """
    Snap arbitrary start/end timestamps to complete sentence boundaries so clips
    never begin or end mid-sentence.

    Returns (start_sentence_idx, end_sentence_idx, start_seconds, end_seconds).
    """
    if not sentences:
        raise ValueError("Cannot snap clip boundaries without transcribed sentences.")

    # Pick the sentence whose start is closest to requested_start without starting mid-sentence
    start_idx = min(
        range(len(sentences)),
        key=lambda i: abs(sentences[i].start - requested_start),
    )

    # Pick the sentence whose end is closest to requested_end (and >= start_idx)
    end_idx = max(
        start_idx,
        min(
            range(len(sentences)),
            key=lambda i: abs(sentences[i].end - requested_end),
        ),
    )

    # Expand forward if shorter than min_duration and sentences remain
    while (
        end_idx + 1 < len(sentences)
        and (sentences[end_idx].end - sentences[start_idx].start) < min_duration
    ):
        candidate_dur = sentences[end_idx + 1].end - sentences[start_idx].start
        if candidate_dur > max_duration:
            break
        end_idx += 1

    # Shrink from the end if longer than max_duration (never below 1 sentence)
    while (
        end_idx > start_idx
        and (sentences[end_idx].end - sentences[start_idx].start) > max_duration
    ):
        end_idx -= 1

    return (
        start_idx,
        end_idx,
        sentences[start_idx].start,
        sentences[end_idx].end,
    )


def select_first_complete_clip_range(
    sentences: list[SentenceUnit],
    min_duration: float = 12.0,
    max_duration: float = 45.0,
) -> tuple[int, int, float, float]:
    """
    Deterministically pick the first complete multi-sentence span within bounds.
    Used ONLY when the user explicitly requests manual/unranked render testing
    (never presented as AI ranking).
    """
    if not sentences:
        raise ValueError("No sentences available in transcript.")

    start_idx = 0
    end_idx = 0
    for i in range(len(sentences)):
        dur = sentences[i].end - sentences[start_idx].start
        if dur <= max_duration:
            end_idx = i
            if dur >= min_duration:
                break
        else:
            break

    return (
        start_idx,
        end_idx,
        sentences[start_idx].start,
        sentences[end_idx].end,
    )
