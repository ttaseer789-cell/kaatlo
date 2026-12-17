"""Tests for 9:16 vertical crop calculation and speaker-center smoothing."""

from kaatlo_pipeline.framing import compute_crop_x_from_centers, compute_target_9_16_box


def test_landscape_1080p_target_box_is_even_9_16():
    w, h = compute_target_9_16_box(1920, 1080)
    assert h == 1080
    assert w == 608  # 1080 * 9 / 16 = 607.5 -> 608 (even)
    assert w % 2 == 0
    assert h % 2 == 0


def test_speaker_median_resists_outlier_face_detection():
    # Speaker consistently around x=1400, with one false outlier at x=100
    crop_x = compute_crop_x_from_centers(
        face_centers_x=[100.0, 1390.0, 1410.0, 1405.0, 1395.0],
        src_width=1920,
        crop_width=608,
    )
    # Median is 1395 -> 1395 - 304 = 1091
    assert 1080 <= crop_x <= 1110


def test_fallback_centers_when_no_faces():
    crop_x = compute_crop_x_from_centers([], src_width=1920, crop_width=608)
    assert crop_x == (1920 - 608) // 2
