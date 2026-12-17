"""End-to-end framing & export tests across all 5 source video types:
1. Landscape 16:9 screen recording (no face / corner PiP) -> Fit + blur, preserves left/right edges
2. Landscape 16:9 talking head (off-center prominent face) -> Smoothed Fill crop
3. Portrait 9:16 phone video -> Direct scale, zero crop
4. Square 1:1 video -> Fit + blur, preserves full square width
5. Phone video with rotation metadata -> Display dimensions applied cleanly, upright 1080x1920 out
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import cv2

from kaatlo_pipeline.captions import CaptionCue
from kaatlo_pipeline.framing import plan_vertical_framing
from kaatlo_pipeline.media import probe_video, resolve_ffmpeg_binaries
from kaatlo_pipeline.models import CaptionStyle
from kaatlo_pipeline.render import render_clip_with_custom_cues


def _make_sample_mp4(
    out_path: Path,
    *,
    width: int,
    height: int,
    vf: str = "",
    rotation: int | None = None,
    duration: float = 2.5,
) -> Path:
    """Generate a real H.264/AAC MP4 using FFmpeg with optional filtergraph and rotation metadata."""
    bins = resolve_ffmpeg_binaries()
    filter_arg = vf if vf else "null"
    cmd = [
        bins.ffmpeg,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=#1E293B:s={width}x{height}:d={duration}:r=24",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={duration}",
        "-vf",
        filter_arg,
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "96k",
    ]
    target = out_path if rotation is None else out_path.with_name(f"raw_{out_path.name}")
    cmd.append(str(target))

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"FFmpeg fixture build failed: {proc.stderr[-800:]}"

    if rotation is not None:
        rot_cmd = [
            bins.ffmpeg,
            "-y",
            "-noautorotate",
            "-display_rotation:v:0",
            str(rotation),
            "-i",
            str(target),
            "-c",
            "copy",
            str(out_path),
        ]
        rot_proc = subprocess.run(rot_cmd, capture_output=True, text=True, check=False)
        assert rot_proc.returncode == 0, f"FFmpeg rotation copy failed: {rot_proc.stderr[-800:]}"
        target.unlink(missing_ok=True)
    return out_path


def _read_first_frame(mp4_path: Path):
    cap = cv2.VideoCapture(str(mp4_path))
    assert cap.isOpened()
    try:
        ok, frame = cap.read()
        assert ok and frame is not None
        return frame
    finally:
        cap.release()


def test_landscape_screen_recording_auto_uses_fit_and_preserves_edges(tmp_path: Path):
    # 1280x720 landscape screen recording with bright GREEN bar at left edge and RED bar at right edge
    src = _make_sample_mp4(
        tmp_path / "screen_16_9.mp4",
        width=1280,
        height=720,
        vf=(
            "drawbox=x=0:y=260:w=80:h=200:color=lime:t=fill,"
            "drawbox=x=1200:y=260:w=80:h=200:color=red:t=fill"
        ),
    )

    plan = plan_vertical_framing(src, 0.0, 2.5, framing_mode="auto")
    assert plan.render_mode == "fit_blur"
    assert plan.strategy == "auto_fit_screen_or_no_face"

    out = render_clip_with_custom_cues(
        source_video=src,
        clip_id="screen-auto",
        source_mode="manual_range",
        start_seconds=0.0,
        end_seconds=2.5,
        cues=[CaptionCue(start=0.2, end=2.0, text="Screen walkthrough preserved")],
        language_code="en",
        output_dir=tmp_path / "out_auto",
        style=CaptionStyle(framing_mode="auto"),
    )
    assert out.verified_media.width == 1080
    assert out.verified_media.height == 1920
    assert out.verified_media.rotation == 0
    assert out.crop_strategy == "auto_fit_screen_or_no_face"

    # Left and right colored edge markers MUST remain visible in the centered 1080x608 band (y=656..1264)
    frame = _read_first_frame(Path(out.mp4_path))
    assert frame.shape[:2] == (1920, 1080)
    # BGR: green on far left center band (y=960, x=30), red on far right center band (y=960, x=1050)
    b_l, g_l, r_l = frame[960, 30]
    b_r, g_r, r_r = frame[960, 1050]
    assert int(g_l) > 180 and int(r_l) < 80, f"Left edge lost: BGR={(b_l, g_l, r_l)}"
    assert int(r_r) > 180 and int(g_r) < 80, f"Right edge lost: BGR={(b_r, g_r, r_r)}"

    # Manual Fill override crops to center strip
    fill_plan = plan_vertical_framing(src, 0.0, 2.5, framing_mode="fill")
    assert fill_plan.render_mode == "fill_crop"
    assert fill_plan.width == 404


def test_landscape_talking_head_uses_face_fill_while_corner_pip_uses_fit(
    tmp_path: Path, monkeypatch
):
    # Off-center right-side talking head marker in blue at x=920 (height > 13%)
    src = _make_sample_mp4(
        tmp_path / "talking_head.mp4",
        width=1280,
        height=720,
        vf="drawbox=x=860:y=180:w=120:h=240:color=blue:t=fill",
    )

    class _FakeCascadeProminentRight:
        def __init__(self, *_args):
            pass

        def detectMultiScale(self, gray, **_kwargs):
            # Coordinate inside 640x360 scaled frame corresponding to x=920 (half=460), big face h=110
            return [(415, 90, 90, 110)]

    monkeypatch.setattr(cv2, "CascadeClassifier", _FakeCascadeProminentRight, raising=False)
    plan = plan_vertical_framing(src, 0.0, 2.5, framing_mode="auto")
    assert plan.render_mode == "fill_crop"
    assert plan.strategy == "auto_fill_face_median"
    # Crop box (404 wide) centered on x=920 -> x around 718
    assert 680 <= plan.x <= 750

    out = render_clip_with_custom_cues(
        source_video=src,
        clip_id="talking-auto",
        source_mode="manual_range",
        start_seconds=0.0,
        end_seconds=2.5,
        cues=[CaptionCue(start=0.2, end=2.0, text="Talking head tracked cleanly")],
        language_code="en",
        output_dir=tmp_path / "out_talking",
        style=CaptionStyle(framing_mode="auto"),
    )
    assert out.verified_media.width == 1080
    assert out.verified_media.height == 1920
    assert out.crop_strategy == "auto_fill_face_median"

    # Tiny corner webcam PiP (e.g. Loom/OBS bubble in bottom-right corner, h < 12% of frame) -> FIT mode!
    class _FakeCascadeTinyCornerPip:
        def __init__(self, *_args):
            pass

        def detectMultiScale(self, gray, **_kwargs):
            return [(560, 300, 36, 36)]

    monkeypatch.setattr(cv2, "CascadeClassifier", _FakeCascadeTinyCornerPip, raising=False)
    pip_plan = plan_vertical_framing(src, 0.0, 2.5, framing_mode="auto")
    assert pip_plan.render_mode == "fit_blur"
    assert pip_plan.strategy == "auto_fit_screen_or_no_face"


def test_portrait_phone_video_scales_directly_with_zero_crop(tmp_path: Path):
    src = _make_sample_mp4(
        tmp_path / "portrait_9_16.mp4",
        width=720,
        height=1280,
        vf="drawbox=x=20:y=600:w=680:h=80:color=yellow:t=fill",
    )
    plan = plan_vertical_framing(src, 0.0, 2.5, framing_mode="auto")
    assert plan.render_mode == "native_scale"
    assert plan.strategy == "native_vertical_scale"
    assert (plan.width, plan.height) == (720, 1280)

    out = render_clip_with_custom_cues(
        source_video=src,
        clip_id="portrait-auto",
        source_mode="manual_range",
        start_seconds=0.0,
        end_seconds=2.5,
        cues=[],
        language_code="en",
        output_dir=tmp_path / "out_portrait",
        style=CaptionStyle(framing_mode="auto"),
    )
    assert out.verified_media.width == 1080
    assert out.verified_media.height == 1920
    assert out.verified_media.rotation == 0


def test_square_video_auto_uses_fit_and_preserves_full_width(tmp_path: Path):
    src = _make_sample_mp4(
        tmp_path / "square_1_1.mp4",
        width=720,
        height=720,
        vf=(
            "drawbox=x=0:y=300:w=60:h=120:color=cyan:t=fill,"
            "drawbox=x=660:y=300:w=60:h=120:color=magenta:t=fill"
        ),
    )
    plan = plan_vertical_framing(src, 0.0, 2.5, framing_mode="auto")
    assert plan.render_mode == "fit_blur"
    assert plan.strategy == "auto_fit_square_or_non916"

    out = render_clip_with_custom_cues(
        source_video=src,
        clip_id="square-auto",
        source_mode="manual_range",
        start_seconds=0.0,
        end_seconds=2.5,
        cues=[],
        language_code="en",
        output_dir=tmp_path / "out_square",
        style=CaptionStyle(framing_mode="auto"),
    )
    assert out.verified_media.width == 1080
    assert out.verified_media.height == 1920
    assert out.verified_media.rotation == 0

    # Verify both left (cyan) and right (magenta) edges remain inside the centered 1080x1080 square
    frame = _read_first_frame(Path(out.mp4_path))
    b_l, g_l, r_l = frame[960, 25]
    b_r, g_r, r_r = frame[960, 1055]
    assert int(b_l) > 180 and int(g_l) > 180 and int(r_l) < 80
    assert int(b_r) > 180 and int(r_r) > 180 and int(g_r) < 80


def test_rotated_phone_video_metadata_produces_upright_1080x1920(tmp_path: Path):
    # Coded 1280x720 with rotation=90 metadata -> real display size MUST be 720x1280 portrait!
    src = _make_sample_mp4(
        tmp_path / "rotated_phone.mp4",
        width=1280,
        height=720,
        rotation=90,
        vf="drawbox=x=100:y=100:w=200:h=520:color=lime:t=fill",
    )
    info = probe_video(src, require_audio=True)
    assert info.width == 720
    assert info.height == 1280
    assert info.rotation in (90, 270)

    plan = plan_vertical_framing(src, 0.0, 2.5, framing_mode="auto")
    assert plan.render_mode == "native_scale"
    assert plan.strategy == "native_vertical_scale"

    out = render_clip_with_custom_cues(
        source_video=src,
        clip_id="rotated-auto",
        source_mode="manual_range",
        start_seconds=0.0,
        end_seconds=2.5,
        cues=[],
        language_code="en",
        output_dir=tmp_path / "out_rotated",
        style=CaptionStyle(framing_mode="auto"),
    )
    assert out.verified_media.width == 1080
    assert out.verified_media.height == 1920
    assert out.verified_media.rotation == 0
