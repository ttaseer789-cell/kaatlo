"""Tests for RTL captions, SRT/VTT/ASS formatting, and WCAG contrast warnings."""

from pathlib import Path

from kaatlo_pipeline.captions import (
    build_caption_cues,
    calculate_contrast_ratio,
    check_caption_contrast,
    is_rtl_language,
    write_ass,
    write_srt,
    write_vtt,
)
from kaatlo_pipeline.models import CaptionStyle, WordTimestamp


def test_rtl_language_detection():
    assert is_rtl_language("ur") is True
    assert is_rtl_language("ar") is True
    assert is_rtl_language("en") is False
    assert is_rtl_language("en", rtl_override=True) is True


def test_wcag_contrast_warning():
    good_style = CaptionStyle(primary_color="#FFFFFF", background_color="#0F172A")
    ratio_good, warn_good = check_caption_contrast(good_style)
    assert ratio_good > 15.0
    assert warn_good is None

    bad_style = CaptionStyle(primary_color="#CBD5E1", background_color="#E2E8F0")
    ratio_bad, warn_bad = check_caption_contrast(bad_style)
    assert ratio_bad < 2.0
    assert warn_bad is not None
    assert "WCAG" in warn_bad


def test_generate_srt_vtt_and_rtl_ass(tmp_path: Path):
    words = [
        WordTimestamp(word="سلام", start=10.0, end=10.6, probability=0.9),
        WordTimestamp(word="دوستو،", start=10.7, end=11.4, probability=0.9),
        WordTimestamp(word="آج", start=11.5, end=11.9, probability=0.9),
        WordTimestamp(word="سیکھیں", start=12.0, end=12.8, probability=0.9),
    ]
    cues = build_caption_cues(words, clip_start=10.0, clip_end=13.0)
    assert len(cues) == 1
    assert cues[0].start == 0.0

    srt = write_srt(cues, tmp_path / "urdu.srt")
    vtt = write_vtt(cues, tmp_path / "urdu.vtt")
    ass, font_used, rtl = write_ass(
        cues,
        tmp_path / "urdu.ass",
        clip_duration=3.0,
        language_code="ur",
        style=CaptionStyle(end_card_text="مکمل ویڈیو دیکھیں"),
    )

    assert "00:00:00,000 -->" in srt.read_text(encoding="utf-8")
    assert vtt.read_text(encoding="utf-8").startswith("WEBVTT")
    ass_text = ass.read_text(encoding="utf-8-sig")
    assert rtl is True
    assert font_used != ""
    assert "\u202Bسلام" in ass_text
    assert "EndCard" in ass_text
    assert calculate_contrast_ratio("#FFFFFF", "#000000") == 21.0
