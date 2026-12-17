"""Tests for Windows FFmpeg path escaping and media validation guards."""

from pathlib import Path
import pytest

from kaatlo_pipeline.media import MediaError, probe_video
from kaatlo_pipeline.render import escape_ffmpeg_filter_path


def test_escape_ffmpeg_filter_path_escapes_windows_drive_colon():
    p = Path(r"C:\Users\User\Desktop\clip-01.ass")
    escaped = escape_ffmpeg_filter_path(p)
    assert "\\" not in escaped.replace(r"\:", "")
    assert r"\:" in escaped or escaped.startswith("/")


def test_probe_video_rejects_missing_file(tmp_path: Path):
    missing = tmp_path / "does_not_exist.mp4"
    with pytest.raises(MediaError, match="does not exist"):
        probe_video(missing)
