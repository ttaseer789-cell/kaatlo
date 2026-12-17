"""Accessible multilingual caption generation (SRT, VTT, ASS) with RTL and WCAG contrast checks."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from kaatlo_pipeline.models import CaptionStyle, WordTimestamp

RTL_LANGUAGE_CODES: frozenset[str] = frozenset({"ar", "ur", "fa", "he", "ps", "sd", "yi"})
WCAG_AA_MIN_CONTRAST = 4.5
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_ARABIC_SCRIPT_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
_URDU_SPECIFIC_RE = re.compile(r"[ٹڈڑںےہھپچژگک]")
_LATIN_LETTER_RE = re.compile(r"[A-Za-z]")


@dataclass(frozen=True)
class CaptionCue:
    """Single timed caption chunk relative to clip start (0.0s)."""

    start: float
    end: float
    text: str


def detect_script_language(text: str, language_code: str | None = None) -> str:
    """
    Resolve effective caption language using ASR language_code + non-Latin Unicode checks.
    Never treats Latin/English text as Hindi/Urdu/Arabic, and prioritizes ASR code between Urdu and Arabic.
    """
    base = (language_code or "en").lower().split("-")[0].strip() or "en"
    if _DEVANAGARI_RE.search(text):
        return "hi"
    if _ARABIC_SCRIPT_RE.search(text):
        if base in ("ur", "ar", "fa", "ps", "sd"):
            return base
        return "ur" if _URDU_SPECIFIC_RE.search(text) else "ar"
    if _LATIN_LETTER_RE.search(text):
        return "en"
    return base


def is_rtl_language(language_code: str | None, rtl_override: bool | None = None) -> bool:
    """Determine whether captions should be rendered right-to-left."""
    if rtl_override is not None:
        return rtl_override
    if not language_code:
        return False
    base = language_code.lower().split("-")[0].strip()
    return base in RTL_LANGUAGE_CODES


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(c * 2 for c in cleaned)
    if len(cleaned) != 6:
        raise ValueError(f"Invalid hex color: {hex_color}")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def _channel(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def calculate_contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    """Compute WCAG 2.1 contrast ratio between foreground and background colors (1.0 - 21.0)."""
    l1 = _relative_luminance(_hex_to_rgb(fg_hex))
    l2 = _relative_luminance(_hex_to_rgb(bg_hex))
    lighter, darker = max(l1, l2), min(l1, l2)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def check_caption_contrast(style: CaptionStyle) -> tuple[float, str | None]:
    """Evaluate caption color readability and warn when contrast is below WCAG AA (4.5:1)."""
    bg_reference = (
        style.background_color
        if style.preset == "high_contrast_box" and style.background_opacity >= 0.45
        else style.outline_color
    )
    ratio = calculate_contrast_ratio(style.primary_color, bg_reference)
    if ratio < WCAG_AA_MIN_CONTRAST:
        return (
            ratio,
            f"Caption contrast ratio is {ratio:.2f}:1 (below WCAG AA 4.5:1). "
            "Choose a darker background/outline or brighter text color for readability.",
        )
    return ratio, None


def resolve_caption_font(language_code: str | None, requested_font: str | None = None) -> str:
    """Pick a script-appropriate font available on the host OS (Windows or Linux font dirs)."""
    if requested_font and requested_font.strip():
        return requested_font.strip()

    lang = (language_code or "en").lower().split("-")[0]

    # Inspect installed font files across Windows & Linux standard font directories
    installed_lower: set[str] = set()
    win_fonts_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    if win_fonts_dir.exists():
        installed_lower.update(p.name.lower() for p in win_fonts_dir.iterdir())
    for linux_dir in (Path("/usr/share/fonts"), Path("/usr/local/share/fonts")):
        if linux_dir.exists():
            installed_lower.update(p.name.lower() for p in linux_dir.rglob("*.tt*"))
            installed_lower.update(p.name.lower() for p in linux_dir.rglob("*.otf"))

    def _has_any(filenames: list[str]) -> bool:
        return any(f.lower() in installed_lower for f in filenames)

    if lang == "ur":
        if _has_any(["NotoNastaliqUrdu-Regular.ttf", "NotoNastaliqUrdu.ttf"]):
            return "Noto Nastaliq Urdu"
        if _has_any(["NotoNaskhArabic-Regular.ttf", "NotoNaskhArabic.ttf"]):
            return "Noto Naskh Arabic"
        if _has_any(["NotoSansArabic-Regular.ttf"]):
            return "Noto Sans Arabic"
        if _has_any(["tahoma.ttf"]):
            return "Tahoma"
        if _has_any(["DejaVuSans.ttf"]):
            return "DejaVu Sans"
        return "Arial"

    if lang in ("ar", "fa", "ps", "sd"):
        if _has_any(["NotoNaskhArabic-Regular.ttf", "NotoNaskhArabic.ttf"]):
            return "Noto Naskh Arabic"
        if _has_any(["NotoSansArabic-Regular.ttf"]):
            return "Noto Sans Arabic"
        if _has_any(["tahoma.ttf"]):
            return "Tahoma"
        if _has_any(["DejaVuSans.ttf"]):
            return "DejaVu Sans"
        return "Arial"

    if lang == "hi":
        if _has_any(["NotoSansDevanagari-Regular.ttf"]):
            return "Noto Sans Devanagari"
        if _has_any(["Nirmala.ttc", "NirmalaUI.ttf"]):
            return "Nirmala UI"
        if _has_any(["DejaVuSans.ttf"]):
            return "DejaVu Sans"
        return "Arial"

    if _has_any(["segoeui.ttf"]):
        return "Segoe UI"
    if _has_any(["NotoSans-Regular.ttf"]):
        return "Noto Sans"
    if _has_any(["DejaVuSans.ttf"]):
        return "DejaVu Sans"
    return "Arial"


def build_caption_cues(
    words: list[WordTimestamp],
    clip_start: float,
    clip_end: float,
    max_words_per_cue: int = 6,
    max_chars_per_cue: int = 38,
) -> list[CaptionCue]:
    """
    Group word-level timestamps within [clip_start, clip_end] into readable,
    short-form caption cues with clip-relative timing.
    """
    clip_words = [
        w for w in words if w.end > clip_start + 0.01 and w.start < clip_end - 0.01
    ]
    if not clip_words:
        return []

    cues: list[CaptionCue] = []
    bucket: list[WordTimestamp] = []

    def flush() -> None:
        if not bucket:
            return
        rel_start = max(0.0, bucket[0].start - clip_start)
        rel_end = min(clip_end - clip_start, max(rel_start + 0.25, bucket[-1].end - clip_start))
        text = " ".join(w.word.strip() for w in bucket if w.word.strip()).strip()
        if text:
            cues.append(CaptionCue(start=round(rel_start, 3), end=round(rel_end, 3), text=text))
        bucket.clear()

    for w in clip_words:
        if bucket:
            candidate_text = " ".join(x.word for x in bucket) + " " + w.word
            gap = w.start - bucket[-1].end
            if (
                len(bucket) >= max_words_per_cue
                or len(candidate_text) > max_chars_per_cue
                or gap >= 0.75
            ):
                flush()
        bucket.append(w)

    flush()
    return cues


def _fmt_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def _fmt_vtt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}.{ms:03d}"


def _fmt_ass_time(seconds: float) -> str:
    cs_total = max(0, int(round(seconds * 100)))
    hrs, rem = divmod(cs_total, 360_000)
    mins, rem = divmod(rem, 6_000)
    secs, cs = divmod(rem, 100)
    return f"{hrs:d}:{mins:02d}:{secs:02d}.{cs:02d}"


def _hex_to_ass_color(hex_color: str, alpha_0_to_1: float = 1.0) -> str:
    """Convert #RRGGBB + opacity (1.0=opaque) to ASS &HAABBGGRR (00=opaque, FF=transparent)."""
    r, g, b = _hex_to_rgb(hex_color)
    ass_alpha = int(round((1.0 - max(0.0, min(1.0, alpha_0_to_1))) * 255))
    return f"&H{ass_alpha:02X}{b:02X}{g:02X}{r:02X}"


def _escape_ass_text(text: str, rtl: bool) -> str:
    escaped = text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")
    if rtl:
        # Unicode Right-to-Left Embedding (RLE) + Pop Directional Formatting (PDF)
        # keeps punctuation and mixed numerals aligned cleanly in libass/HarfBuzz.
        return f"\u202B{escaped}\u202C"
    return escaped


def write_srt(cues: list[CaptionCue], output_path: Path) -> Path:
    """Write UTF-8 SRT subtitle file for editing tools and accessibility."""
    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for idx, cue in enumerate(cues, start=1):
        lines.append(str(idx))
        lines.append(f"{_fmt_srt_time(cue.start)} --> {_fmt_srt_time(cue.end)}")
        lines.append(cue.text)
        lines.append("")
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def write_vtt(cues: list[CaptionCue], output_path: Path) -> Path:
    """Write UTF-8 WebVTT subtitle file for web players and accessibility."""
    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = ["WEBVTT", ""]
    for cue in cues:
        lines.append(f"{_fmt_vtt_time(cue.start)} --> {_fmt_vtt_time(cue.end)}")
        lines.append(cue.text)
        lines.append("")
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def write_ass(
    cues: list[CaptionCue],
    output_path: Path,
    clip_duration: float,
    language_code: str | None,
    style: CaptionStyle | None = None,
) -> tuple[Path, str, bool]:
    """
    Write a 1080x1920 styled ASS subtitle file with safe vertical margins,
    high-contrast styling, RTL support, and optional end-card attribution line.

    Returns (ass_path, font_used, is_rtl).
    """
    cfg = style or CaptionStyle()
    combined_text = " ".join(c.text for c in cues)
    effective_lang = detect_script_language(combined_text, language_code)
    rtl = is_rtl_language(effective_lang, cfg.rtl_override)
    if cfg.rtl_override is None and any(
        is_rtl_language(detect_script_language(c.text, effective_lang), None) for c in cues
    ):
        rtl = True
    font_name = resolve_caption_font(effective_lang, cfg.font_name)

    primary_ass = _hex_to_ass_color(cfg.primary_color, 1.0)
    if cfg.preset == "high_contrast_box":
        border_style = 3  # Opaque box behind text
        outline_ass = _hex_to_ass_color(cfg.background_color, cfg.background_opacity)
        back_ass = outline_ass
        outline_px = 14
        shadow_px = 0
    else:
        border_style = 1  # Outline + subtle drop shadow
        outline_ass = _hex_to_ass_color(cfg.outline_color, 1.0)
        back_ass = _hex_to_ass_color("#000000", 0.55)
        outline_px = max(2, cfg.outline_width)
        shadow_px = 2

    # Safe vertical margins for Shorts / Reels / TikTok overlays
    if cfg.position == "top":
        alignment = 8
        margin_v = 240
    elif cfg.position == "center":
        alignment = 5
        margin_v = 80
    else:
        alignment = 2
        margin_v = 360

    endcard_primary = _hex_to_ass_color("#E2E8F0", 1.0)
    endcard_box = _hex_to_ass_color("#0F172A", 0.88)

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{cfg.font_size},{primary_ass},{primary_ass},{outline_ass},{back_ass},-1,0,0,0,100,100,0,0,{border_style},{outline_px},{shadow_px},{alignment},80,80,{margin_v},1
Style: EndCard,{font_name},40,{endcard_primary},{endcard_primary},{endcard_box},{endcard_box},0,0,0,0,100,100,0,0,3,12,0,8,70,70,130,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events: list[str] = []
    for cue in cues:
        cue_lang = detect_script_language(cue.text, effective_lang)
        cue_rtl = is_rtl_language(cue_lang, cfg.rtl_override)
        text = _escape_ass_text(cue.text, rtl=cue_rtl)
        events.append(
            f"Dialogue: 0,{_fmt_ass_time(cue.start)},{_fmt_ass_time(cue.end)},Default,,0,0,0,,{text}"
        )

    if cfg.end_card_text and cfg.end_card_text.strip() and clip_duration >= 2.5:
        ec_start = max(0.0, clip_duration - min(3.5, clip_duration * 0.3))
        ec_text = _escape_ass_text(cfg.end_card_text.strip(), rtl=rtl)
        events.append(
            f"Dialogue: 1,{_fmt_ass_time(ec_start)},{_fmt_ass_time(clip_duration)},EndCard,,0,0,0,,{ec_text}"
        )

    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(header + "\n".join(events) + "\n", encoding="utf-8-sig")
    return out, font_name, rtl
