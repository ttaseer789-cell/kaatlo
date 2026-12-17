"""Media probing, binary resolution, and FFmpeg audio extraction."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from kaatlo_pipeline.config import PipelineSettings
from kaatlo_pipeline.models import MediaInfo


class MediaError(RuntimeError):
    """Raised when input media cannot be probed, validated, or processed."""


@dataclass(frozen=True)
class FFmpegBinaries:
    ffmpeg: str
    ffprobe: str


def resolve_ffmpeg_binaries(settings: PipelineSettings | None = None) -> FFmpegBinaries:
    """Resolve ffmpeg and ffprobe from settings, system PATH, or static-ffmpeg."""
    ffmpeg_bin: str | None = None
    ffprobe_bin: str | None = None

    if settings:
        if settings.ffmpeg_path and settings.ffmpeg_path.is_file():
            ffmpeg_bin = str(settings.ffmpeg_path)
        if settings.ffprobe_path and settings.ffprobe_path.is_file():
            ffprobe_bin = str(settings.ffprobe_path)

    ffmpeg_bin = ffmpeg_bin or shutil.which("ffmpeg")
    ffprobe_bin = ffprobe_bin or shutil.which("ffprobe")

    if not ffmpeg_bin or not ffprobe_bin:
        try:
            import static_ffmpeg  # type: ignore[import-untyped]
            from static_ffmpeg.run import get_or_fetch_platform_executables_else_raise  # type: ignore[import-untyped]

            static_ffmpeg.add_paths()
            fetched_ffmpeg, fetched_ffprobe = get_or_fetch_platform_executables_else_raise()
            ffmpeg_bin = ffmpeg_bin or fetched_ffmpeg
            ffprobe_bin = ffprobe_bin or fetched_ffprobe
        except Exception as exc:
            raise MediaError(
                "FFmpeg/ffprobe were not found on PATH and static-ffmpeg could not provide them. "
                "Install FFmpeg or set FFMPEG_PATH and FFPROBE_PATH in .env."
            ) from exc

    return FFmpegBinaries(ffmpeg=ffmpeg_bin, ffprobe=ffprobe_bin)


def _parse_fps(rate_str: str | None) -> float:
    if not rate_str or rate_str in ("0/0", "N/A"):
        return 30.0
    if "/" in rate_str:
        num_str, den_str = rate_str.split("/", 1)
        try:
            num, den = float(num_str), float(den_str)
            if den > 0 and num > 0:
                return round(num / den, 3)
        except ValueError:
            return 30.0
    try:
        val = float(rate_str)
        return round(val, 3) if val > 0 else 30.0
    except ValueError:
        return 30.0


def extract_display_dimensions(video_stream: dict) -> tuple[int, int, int]:
    """
    Compute real post-SAR, post-rotation display dimensions `(width, height, rotation)`
    from an ffprobe video stream dictionary.
    """
    coded_w = int(video_stream.get("width") or 0)
    coded_h = int(video_stream.get("height") or 0)
    if coded_w <= 0 or coded_h <= 0:
        return coded_w, coded_h, 0

    # Apply non-square pixel aspect ratio if specified cleanly (e.g. "4:3")
    sar_raw = str(video_stream.get("sample_aspect_ratio") or "")
    if ":" in sar_raw:
        try:
            num_s, den_s = sar_raw.split(":", 1)
            num, den = float(num_s), float(den_s)
            if num > 0 and den > 0 and abs(num - den) > 1e-4:
                coded_w = max(2, int(round(coded_w * (num / den))))
        except ValueError:
            pass

    raw_rot: float | None = None
    for side in video_stream.get("side_data_list") or []:
        if isinstance(side, dict) and "rotation" in side and side["rotation"] is not None:
            try:
                raw_rot = float(side["rotation"])
                break
            except (TypeError, ValueError):
                pass

    if raw_rot is None:
        tags = video_stream.get("tags") or {}
        if isinstance(tags, dict) and tags.get("rotate") is not None:
            try:
                raw_rot = float(tags["rotate"])
            except (TypeError, ValueError):
                raw_rot = 0.0

    normalized_rot = int(round(raw_rot or 0.0)) % 360
    if normalized_rot in (90, 270):
        return coded_h, coded_w, normalized_rot
    return coded_w, coded_h, normalized_rot


def probe_video(
    video_path: Path,
    binaries: FFmpegBinaries | None = None,
    require_audio: bool = True,
) -> MediaInfo:
    """Inspect a video file with ffprobe and validate real video/audio streams."""
    path = Path(video_path).resolve()
    if not path.exists() or not path.is_file():
        raise MediaError(f"Video file does not exist: {path}")

    bins = binaries or resolve_ffmpeg_binaries()
    cmd = [
        bins.ffprobe,
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise MediaError(f"ffprobe failed for {path.name}: {proc.stderr.strip()}")

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise MediaError(f"ffprobe returned invalid JSON for {path.name}") from exc

    streams = payload.get("streams", [])
    fmt = payload.get("format", {})

    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    if not video_stream:
        raise MediaError(f"File has no valid video stream: {path.name}")
    if require_audio and not audio_stream:
        raise MediaError(
            f"File has no audio stream to transcribe: {path.name}. "
            "Kaatlo requires spoken audio to detect meaningful clips."
        )

    duration_raw = fmt.get("duration") or video_stream.get("duration")
    try:
        duration = float(duration_raw)
    except (TypeError, ValueError) as exc:
        raise MediaError(f"Could not determine duration for {path.name}") from exc

    if duration <= 0:
        raise MediaError(f"Video duration must be positive (got {duration}): {path.name}")

    width, height, rotation = extract_display_dimensions(video_stream)
    if width <= 0 or height <= 0:
        raise MediaError(f"Invalid video dimensions ({width}x{height}) for {path.name}")

    fps = _parse_fps(
        video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate")
    )

    return MediaInfo(
        path=str(path),
        container_format=str(fmt.get("format_name", "unknown")),
        duration_seconds=round(duration, 3),
        width=width,
        height=height,
        rotation=rotation,
        fps=fps,
        video_codec=str(video_stream.get("codec_name", "unknown")),
        audio_codec=str(audio_stream.get("codec_name")) if audio_stream else None,
        has_audio=audio_stream is not None,
        file_size_bytes=path.stat().st_size,
    )


def extract_audio(
    video_path: Path,
    output_wav: Path,
    binaries: FFmpegBinaries | None = None,
) -> Path:
    """Extract 16 kHz mono 16-bit PCM WAV audio optimized for Whisper transcription."""
    bins = binaries or resolve_ffmpeg_binaries()
    out = Path(output_wav).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        bins.ffmpeg,
        "-y",
        "-i",
        str(Path(video_path).resolve()),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        raise MediaError(f"Audio extraction failed: {proc.stderr.strip()}")
    return out
