"""Real media content inspection using ffprobe (never trust file extension alone)."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from kaatlo_api.config import Settings, get_settings


class InvalidMediaError(ValueError):
    """Raised when an uploaded file fails ffprobe container/stream/duration verification."""


@dataclass(frozen=True)
class ProbedVideoMeta:
    container_format: str
    duration_seconds: float
    width: int
    height: int
    video_codec: str
    audio_codec: str
    rotation: int = 0


def resolve_ffprobe_binary(settings: Settings | None = None) -> str:
    """Resolve ffprobe from env, PATH, or sibling Phase 0 pipeline static-ffmpeg cache."""
    cfg = settings or get_settings()
    if cfg.ffprobe_path and cfg.ffprobe_path.is_file():
        return str(cfg.ffprobe_path)
    return _resolve_media_binary("ffprobe")


def resolve_ffmpeg_binary(settings: Settings | None = None) -> str:
    """Resolve ffmpeg from env, PATH, or sibling Phase 0 pipeline static-ffmpeg cache."""
    return _resolve_media_binary("ffmpeg")


def _resolve_media_binary(name: str) -> str:
    from_path = shutil.which(name)
    if from_path:
        return from_path

    # Check Phase 0 pipeline venv or current venv static_ffmpeg binaries
    cwd_candidates = [
        Path(f"../pipeline/.venv/Lib/site-packages/static_ffmpeg/bin/win32/{name}.exe"),
        Path(f"pipeline/.venv/Lib/site-packages/static_ffmpeg/bin/win32/{name}.exe"),
    ]
    for cand in cwd_candidates:
        if cand.is_file():
            return str(cand.resolve())

    for root in (Path("../pipeline/.venv"), Path("pipeline/.venv"), Path(".venv")):
        if root.exists():
            matches = list(root.rglob(f"{name}*"))
            for m in matches:
                if m.is_file() and m.suffix.lower() in ("", ".exe"):
                    return str(m.resolve())

    raise RuntimeError(
        f"{name} binary not found. Install FFmpeg or set FFMPEG_PATH / FFPROBE_PATH in .env."
    )


def probe_uploaded_video(file_path: Path, settings: Settings | None = None) -> ProbedVideoMeta:
    """Inspect uploaded video file with ffprobe and validate real video + audio streams."""
    ffprobe_bin = resolve_ffprobe_binary(settings)
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(file_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise InvalidMediaError(
            "Uploaded file could not be decoded as a valid MP4/MOV video."
        )

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise InvalidMediaError("Media probe returned invalid metadata.") from exc

    streams = payload.get("streams", [])
    fmt = payload.get("format", {})
    fmt_name = str(fmt.get("format_name", "")).lower()

    if not any(tag in fmt_name for tag in ("mp4", "mov", "m4a", "3gp", "mj2")):
        raise InvalidMediaError(
            f"Unsupported container format '{fmt_name}'. Only MP4 and MOV videos are accepted."
        )

    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    if not video_stream:
        raise InvalidMediaError("File does not contain a valid video stream.")
    if not audio_stream:
        raise InvalidMediaError(
            "File does not contain an audio stream. Kaatlo requires spoken audio to clip."
        )

    duration_raw = fmt.get("duration") or video_stream.get("duration")
    try:
        duration = float(duration_raw)
    except (TypeError, ValueError) as exc:
        raise InvalidMediaError("Could not verify video duration.") from exc

    if duration <= 0:
        raise InvalidMediaError("Video duration must be greater than zero seconds.")

    from kaatlo_pipeline.media import extract_display_dimensions

    width, height, rotation = extract_display_dimensions(video_stream)
    if width <= 0 or height <= 0:
        raise InvalidMediaError("Video dimensions are invalid.")

    return ProbedVideoMeta(
        container_format=fmt_name,
        duration_seconds=round(duration, 3),
        width=width,
        height=height,
        video_codec=str(video_stream.get("codec_name", "unknown")),
        audio_codec=str(audio_stream.get("codec_name", "unknown")),
        rotation=rotation,
    )
