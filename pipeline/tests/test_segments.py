"""Tests for sentence-boundary segmentation across LTR and RTL scripts."""

from kaatlo_pipeline.models import WordTimestamp
from kaatlo_pipeline.segments import (
    build_sentence_units,
    select_first_complete_clip_range,
    snap_range_to_sentence_boundaries,
)


def _make_words(tokens: list[str], step: float = 0.5, gap_after: dict[int, float] | None = None):
    gap_after = gap_after or {}
    t = 0.0
    out: list[WordTimestamp] = []
    for idx, tok in enumerate(tokens):
        out.append(WordTimestamp(word=tok, start=round(t, 3), end=round(t + step, 3), probability=0.95))
        t += step + gap_after.get(idx, 0.05)
    return out


def test_splits_english_sentences_and_preserves_abbreviations():
    words = _make_words(["Dr.", "Khan", "explained", "it.", "Then", "he", "paused?"])
    sentences = build_sentence_units(words)
    assert len(sentences) == 2
    assert sentences[0].text == "Dr. Khan explained it."
    assert sentences[1].text == "Then he paused?"


def test_splits_urdu_and_arabic_punctuation():
    words = _make_words(["یہ", "ایک", "مثال", "ہے۔", "کیا", "آپ", "سمجھے؟"])
    sentences = build_sentence_units(words)
    assert len(sentences) == 2
    assert sentences[0].text.endswith("ہے۔")
    assert sentences[1].text.endswith("سمجھے؟")


def test_splits_on_long_pause_without_punctuation():
    words = _make_words(
        ["First", "thought", "without", "period", "Second", "thought", "starts"],
        gap_after={3: 1.5},
    )
    sentences = build_sentence_units(words)
    assert len(sentences) == 2
    assert sentences[0].text == "First thought without period"
    assert sentences[1].text == "Second thought starts"


def test_snap_range_never_cuts_mid_sentence():
    words = _make_words(
        [
            "One", "two", "three.",
            "Four", "five", "six.",
            "Seven", "eight", "nine.",
        ],
        step=1.0,
    )
    sentences = build_sentence_units(words)
    # Request mid-sentence timestamps inside sentence 0 and sentence 2
    s_idx, e_idx, start_s, end_s = snap_range_to_sentence_boundaries(
        sentences, requested_start=1.4, requested_end=7.8, min_duration=2.0, max_duration=30.0
    )
    assert start_s == sentences[s_idx].start
    assert end_s == sentences[e_idx].end
    assert s_idx <= e_idx


def test_select_first_complete_clip_range():
    words = _make_words(["A", "b.", "C", "d.", "E", "f."], step=2.0)
    sentences = build_sentence_units(words)
    s_idx, e_idx, start_s, end_s = select_first_complete_clip_range(
        sentences, min_duration=6.0, max_duration=15.0
    )
    assert s_idx == 0
    assert end_s - start_s >= 6.0
    assert end_s == sentences[e_idx].end
