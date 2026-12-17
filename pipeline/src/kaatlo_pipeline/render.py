"""Real 9:16 vertical MP4 rendering with FFmpeg caption burn-in and optional watermark."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Literal

from kaatlo_pipeline.captions import (
    CaptionCue,
    build_caption_cues,
    check_caption_contrast,
    write_ass,
    write_srt,
    write_vtt,
)
from kaatlo_pipeline.framing import plan_vertical_framing
from kaatlo_pipeline.media import FFmpegBinaries, MediaError, probe_video, resolve_ffmpeg_binaries
from kaatlo_pipeline.models import (
    CaptionStyle,
    ClipCandidate,
    ExportedClipArtifact,
    TranscriptResult,
)


def escape_ffmpeg_filter_path(path: Path) -> str:
    """
    Escape a filesystem path for FFmpeg's libass `ass=` filter argument,
    handling Windows drive letters (C: -> C\\:) and backslashes safely.
    """
    posix = str(path.resolve()).replace("\\", "/")
    posix = posix.replace(":", r"\:")
    posix = posix.replace("'", r"\'")
    posix = posix.replace("[", r"\[").replace("]", r"\]")
    return posix


def render_clip_with_custom_cues(
    source_video: Path,
    clip_id: str,
    source_mode: Literal["ai_ranked", "manual_range"],
    start_seconds: float,
    end_seconds: float,
    cues: list[CaptionCue],
    language_code: str | None,
    output_dir: Path,
    style: CaptionStyle | None = None,
    watermark: bool = False,
    binaries: FFmpegBinaries | None = None,
) -> ExportedClipArtifact:
    """
    Render a real 1080x1920 H.264/AAC MP4 clip from arbitrary timed caption cues,
    generating synchronized ASS burn-in plus standalone SRT and VTT exports.
    """
    if end_seconds <= start_seconds:
        raise ValueError("Clip end_seconds must be greater than start_seconds.")

    bins = binaries or resolve_ffmpeg_binaries()
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    clip_duration = round(end_seconds - start_seconds, 3)
    caption_style = style or CaptionStyle()
    contrast_ratio, contrast_warning = check_caption_contrast(caption_style)

    normalized_cues: list[CaptionCue] = []
    for c in cues:
        text = c.text.strip()
        if not text:
            continue
        c_start = max(0.0, min(clip_duration, round(c.start, 3)))
        c_end = max(c_start + 0.1, min(clip_duration, round(c.end, 3)))
        if c_start < clip_duration:
            normalized_cues.append(CaptionCue(start=c_start, end=c_end, text=text))

    stem = clip_id
    srt_path = write_srt(normalized_cues, out_dir / f"{stem}.srt")
    vtt_path = write_vtt(normalized_cues, out_dir / f"{stem}.vtt")
    ass_path, font_used, is_rtl = write_ass(
        cues=normalized_cues,
        output_path=out_dir / f"{stem}.ass",
        clip_duration=clip_duration,
        language_code=language_code,
        style=caption_style,
    )

    plan = plan_vertical_framing(
        video_path=source_video,
        start_seconds=start_seconds,
        end_seconds=end_seconds,
        framing_mode=caption_style.framing_mode,
        binaries=bins,
    )

    escaped_ass = escape_ffmpeg_filter_path(ass_path)
    post_filters = [f"ass='{escaped_ass}'"]
    if watermark:
        post_filters.append(
            "drawtext=text='Kaatlo Free':fontcolor=white@0.75:fontsize=34:"
            "box=1:boxcolor=black@0.45:boxborderw=10:x=w-tw-40:y=60"
        )
    post_chain = ",".join(post_filters)

    mp4_path = out_dir / f"{stem}.mp4"
    filter_args: list[str]
    if plan.render_mode == "fit_blur":
        filter_complex = (
            "[0:v]split=2[bg][fg];"
            "[bg]scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
            "crop=1080:1920,boxblur=20:2,eq=brightness=-0.06:saturation=0.85,setsar=1[bg_out];"
            "[fg]scale=1080:1920:force_original_aspect_ratio=decrease:flags=lanczos,setsar=1[fg_out];"
            f"[bg_out][fg_out]overlay=(W-w)/2:(H-h)/2,{post_chain}[vout]"
        )
        filter_args = ["-filter_complex", filter_complex, "-map", "[vout]", "-map", "0:a?"]
    elif plan.render_mode == "native_scale":
        vf_chain = f"scale=1080:1920:flags=lanczos,setsar=1,{post_chain}"
        filter_args = ["-vf", vf_chain]
    else:
        vf_chain = (
            f"crop={plan.width}:{plan.height}:{plan.x}:{plan.y},"
            f"scale=1080:1920:flags=lanczos,setsar=1,{post_chain}"
        )
        filter_args = ["-vf", vf_chain]

    cmd = [
        bins.ffmpeg,
        "-y",
        "-ss",
        f"{start_seconds:.3f}",
        "-i",
        str(Path(source_video).resolve()),
        "-t",
        f"{clip_duration:.3f}",
        *filter_args,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "21",
        "-pix_fmt",
        "yuv420p",
        "-metadata:s:v:0",
        "rotate=0",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(mp4_path),
    ]

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not mp4_path.exists() or mp4_path.stat().st_size == 0:
        raise MediaError(
            f"FFmpeg clip export failed for {clip_id}: {proc.stderr.strip()[-1000:]}"
        )

    verified = probe_video(mp4_path, binaries=bins, require_audio=True)

    return ExportedClipArtifact(
        clip_id=clip_id,
        source_mode=source_mode,
        mp4_path=str(mp4_path),
        srt_path=str(srt_path),
        vtt_path=str(vtt_path),
        ass_path=str(ass_path),
        contrast_ratio=contrast_ratio,
        contrast_warning=contrast_warning,
        is_rtl=is_rtl,
        font_used=font_used,
        crop_strategy=plan.strategy,
        verified_media=verified,
    )


def render_clip_mp4(
    source_video: Path,
    clip: ClipCandidate,
    transcript: TranscriptResult,
    output_dir: Path,
    style: CaptionStyle | None = None,
    watermark: bool = False,
    binaries: FFmpegBinaries | None = None,
) -> ExportedClipArtifact:
    """
    Render a real 1080x1920 H.264/AAC MP4 clip from a ClipCandidate and TranscriptResult.
    """
    cues = build_caption_cues(
        words=transcript.words,
        clip_start=clip.start,
        clip_end=clip.end,
    )
    return render_clip_with_custom_cues(
        source_video=source_video,
        clip_id=clip.id,
        source_mode=clip.source_mode,
        start_seconds=clip.start,
        end_seconds=clip.end,
        cues=cues,
        language_code=transcript.language,
        output_dir=output_dir,
        style=style,
        watermark=watermark,
        binaries=binaries,
    )
