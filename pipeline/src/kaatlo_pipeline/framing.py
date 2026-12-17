"""Rotation-aware 9:16 vertical framing (Auto / Fill / Fit) with speaker face detection."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import cv2

from kaatlo_pipeline.media import FFmpegBinaries, probe_video
from kaatlo_pipeline.models import FramingMode

RenderMode = Literal["native_scale", "fill_crop", "fit_blur"]


@dataclass(frozen=True)
class CropWindow:
    """Framing & pixel crop plan for converting a source clip to 1080x1920 vertical."""

    x: int
    y: int
    width: int
    height: int
    strategy: str
    faces_detected_frames: int
    sampled_frames: int
    render_mode: RenderMode = "fill_crop"
    display_width: int = 0
    display_height: int = 0
    rotation: int = 0


def compute_target_9_16_box(src_width: int, src_height: int) -> tuple[int, int]:
    """Compute the largest even-dimensioned 9:16 crop box fitting inside source dimensions."""
    target_aspect = 9.0 / 16.0
    src_aspect = src_width / src_height

    if src_aspect > target_aspect:
        # Landscape or square -> crop horizontally
        crop_h = src_height - (src_height % 2)
        crop_w = int(round(crop_h * target_aspect))
        crop_w -= crop_w % 2
        crop_w = min(crop_w, src_width - (src_width % 2))
    else:
        # Already vertical or taller -> crop vertically
        crop_w = src_width - (src_width % 2)
        crop_h = int(round(crop_w / target_aspect))
        crop_h -= crop_h % 2
        crop_h = min(crop_h, src_height - (src_height % 2))

    return max(2, crop_w), max(2, crop_h)


def compute_crop_x_from_centers(
    face_centers_x: list[float],
    src_width: int,
    crop_width: int,
) -> int:
    """
    Compute a stable, outlier-resistant crop X coordinate centered on the speaker.
    Uses median of detected face centers so single false positives do not jerk the crop.
    """
    max_x = max(0, src_width - crop_width)
    if max_x == 0:
        return 0
    if not face_centers_x:
        return max_x // 2

    sorted_x = sorted(face_centers_x)
    mid = len(sorted_x) // 2
    if len(sorted_x) % 2 == 1:
        median_cx = sorted_x[mid]
    else:
        median_cx = (sorted_x[mid - 1] + sorted_x[mid]) / 2.0

    desired_x = int(round(median_cx - crop_width / 2.0))
    return max(0, min(max_x, desired_x))


def _orient_frame_if_needed(frame, display_w: int, display_h: int, rotation: int):
    """Apply metadata rotation if OpenCV returned unrotated coded frame dimensions."""
    fh, fw = frame.shape[:2]
    if fw == display_w and fh == display_h:
        return frame
    if rotation == 90:
        return cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
    if rotation == 270:
        return cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
    if rotation == 180:
        return cv2.rotate(frame, cv2.ROTATE_180)
    return frame


def _detect_prominent_faces(
    video_path: Path,
    start_seconds: float,
    end_seconds: float,
    display_w: int,
    display_h: int,
    rotation: int,
    sample_fps: float = 1.5,
) -> tuple[list[float], list[float], list[bool], int]:
    """
    Sample frames across [start_seconds, end_seconds] and detect frontal speaker faces.
    Returns `(face_centers_x, face_height_ratios, corner_flags, sampled_frames)`.
    """
    cascade_cls = getattr(cv2, "CascadeClassifier", None)
    cascade_dir = getattr(getattr(cv2, "data", None), "haarcascades", None)
    cascade_path = (
        Path(cascade_dir) / "haarcascade_frontalface_default.xml"
        if cascade_dir
        else None
    )
    if cascade_cls is None:
        return [], [], [], 0
    if cascade_path is not None and cascade_path.exists():
        detector = cascade_cls(str(cascade_path))
    elif getattr(cascade_cls, "__module__", "") != "cv2":
        detector = cascade_cls("")
    else:
        return [], [], [], 0

    cap = cv2.VideoCapture(str(Path(video_path).resolve()))
    if not cap.isOpened():
        raise RuntimeError(f"OpenCV could not open video for framing analysis: {video_path}")
    duration = max(0.5, end_seconds - start_seconds)
    num_samples = max(3, min(24, int(duration * sample_fps)))
    step = duration / num_samples

    face_centers_x: list[float] = []
    face_height_ratios: list[float] = []
    face_in_corner_flags: list[bool] = []
    sampled = 0

    try:
        for i in range(num_samples):
            t_ms = (start_seconds + i * step) * 1000.0
            cap.set(cv2.CAP_PROP_POS_MSEC, t_ms)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue

            frame = _orient_frame_if_needed(frame, display_w, display_h, rotation)
            sampled += 1
            fh_orig, fw_orig = frame.shape[:2]

            scale = 1.0
            if fw_orig > 640:
                scale = 640.0 / fw_orig
                small = cv2.resize(
                    frame,
                    (int(fw_orig * scale), max(2, int(fh_orig * scale))),
                    interpolation=cv2.INTER_AREA,
                )
            else:
                small = frame

            small_h, small_w = small.shape[:2]
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            faces = detector.detectMultiScale(
                gray,
                scaleFactor=1.15,
                minNeighbors=5,
                minSize=(36, 36),
            )
            if len(faces) > 0:
                fx, fy, fw, fh = max(faces, key=lambda r: int(r[2]) * int(r[3]))
                cx_small = fx + fw / 2.0
                cy_small = fy + fh / 2.0
                face_centers_x.append(cx_small / scale)
                face_height_ratios.append(fh / max(1, small_h))
                in_x_corner = cx_small < 0.22 * small_w or cx_small > 0.78 * small_w
                in_y_corner = cy_small < 0.25 * small_h or cy_small > 0.75 * small_h
                face_in_corner_flags.append(in_x_corner and in_y_corner)
    finally:
        cap.release()

    return face_centers_x, face_height_ratios, face_in_corner_flags, sampled


def plan_vertical_framing(
    video_path: Path,
    start_seconds: float,
    end_seconds: float,
    framing_mode: FramingMode = "auto",
    sample_fps: float = 1.5,
    binaries: FFmpegBinaries | None = None,
) -> CropWindow:
    """
    Plan rotation-aware 9:16 framing for any source orientation (`auto`, `fill`, or `fit`):
    - Already 9:16 portrait -> scale directly (`native_scale`, no crop).
    - `fit` -> whole frame centered over a blurred 1080x1920 background (`fit_blur`).
    - `fill` -> full-height 9:16 speaker/center crop (`fill_crop`).
    - `auto` -> talking-head landscape uses smoothed face crop (`fill_crop`); screen
      recordings, slides, no-face landscape, corner PiP, square, or non-9:16 use `fit_blur`.
    """
    info = probe_video(Path(video_path), binaries=binaries, require_audio=False)
    src_w, src_h, rotation = info.width, info.height, info.rotation
    src_aspect = src_w / src_h
    target_aspect = 9.0 / 16.0

    # Source already matches 9:16 portrait -> pure scale without cropping
    if abs(src_aspect - target_aspect) <= 0.04:
        return CropWindow(
            x=0,
            y=0,
            width=src_w,
            height=src_h,
            strategy="native_vertical_scale",
            faces_detected_frames=0,
            sampled_frames=0,
            render_mode="native_scale",
            display_width=src_w,
            display_height=src_h,
            rotation=rotation,
        )

    if framing_mode == "fit":
        return CropWindow(
            x=0,
            y=0,
            width=src_w,
            height=src_h,
            strategy="manual_fit_blur",
            faces_detected_frames=0,
            sampled_frames=0,
            render_mode="fit_blur",
            display_width=src_w,
            display_height=src_h,
            rotation=rotation,
        )

    crop_w, crop_h = compute_target_9_16_box(src_w, src_h)
    crop_y = max(0, (src_h - crop_h) // 2)

    if framing_mode == "fill":
        face_centers_x, _h_ratios, _corners, sampled = _detect_prominent_faces(
            video_path=video_path,
            start_seconds=start_seconds,
            end_seconds=end_seconds,
            display_w=src_w,
            display_h=src_h,
            rotation=rotation,
            sample_fps=sample_fps,
        )
        crop_x = compute_crop_x_from_centers(face_centers_x, src_w, crop_w)
        return CropWindow(
            x=crop_x,
            y=crop_y,
            width=crop_w,
            height=crop_h,
            strategy="manual_fill_face" if face_centers_x else "manual_fill_center",
            faces_detected_frames=len(face_centers_x),
            sampled_frames=sampled,
            render_mode="fill_crop",
            display_width=src_w,
            display_height=src_h,
            rotation=rotation,
        )

    # Smart Auto mode:
    # Square (1:1) or non-9:16 portrait/tall -> preserve full width via fit_blur
    if src_aspect <= 1.15:
        return CropWindow(
            x=0,
            y=0,
            width=src_w,
            height=src_h,
            strategy="auto_fit_square_or_non916",
            faces_detected_frames=0,
            sampled_frames=0,
            render_mode="fit_blur",
            display_width=src_w,
            display_height=src_h,
            rotation=rotation,
        )

    # Landscape source -> crop ONLY when a prominent speaker face is consistently present
    face_centers_x, face_height_ratios, face_in_corner_flags, sampled = _detect_prominent_faces(
        video_path=video_path,
        start_seconds=start_seconds,
        end_seconds=end_seconds,
        display_w=src_w,
        display_h=src_h,
        rotation=rotation,
        sample_fps=sample_fps,
    )
    min_hits = 2 if sampled >= 3 else 1
    consistent_face = (
        len(face_centers_x) >= min_hits
        and (len(face_centers_x) / max(1, sampled)) >= 0.5
    )
    if consistent_face and face_height_ratios:
        sorted_ratios = sorted(face_height_ratios)
        median_h_ratio = sorted_ratios[len(sorted_ratios) // 2]
        mostly_corner_pip = (
            (sum(face_in_corner_flags) / len(face_in_corner_flags)) >= 0.7
            and median_h_ratio < 0.16
        )
        if median_h_ratio >= 0.13 and not mostly_corner_pip:
            crop_x = compute_crop_x_from_centers(face_centers_x, src_w, crop_w)
            return CropWindow(
                x=crop_x,
                y=crop_y,
                width=crop_w,
                height=crop_h,
                strategy="auto_fill_face_median",
                faces_detected_frames=len(face_centers_x),
                sampled_frames=sampled,
                render_mode="fill_crop",
                display_width=src_w,
                display_height=src_h,
                rotation=rotation,
            )

    return CropWindow(
        x=0,
        y=0,
        width=src_w,
        height=src_h,
        strategy="auto_fit_screen_or_no_face",
        faces_detected_frames=len(face_centers_x),
        sampled_frames=sampled,
        render_mode="fit_blur",
        display_width=src_w,
        display_height=src_h,
        rotation=rotation,
    )


def plan_vertical_crop(
    video_path: Path,
    start_seconds: float,
    end_seconds: float,
    sample_fps: float = 1.5,
) -> CropWindow:
    """Backward-compatible wrapper for `plan_vertical_framing(..., framing_mode='auto')`."""
    return plan_vertical_framing(
        video_path=video_path,
        start_seconds=start_seconds,
        end_seconds=end_seconds,
        framing_mode="auto",
        sample_fps=sample_fps,
    )
