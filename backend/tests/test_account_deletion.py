"""Verify account deletion permanently removes user records, sessions, and all stored media."""

from __future__ import annotations

from pathlib import Path

from conftest import csrf_headers, register_verify_and_login
from test_projects_and_uploads import _upload_bytes_via_presigned

SAMPLE_MP4 = (
    Path(__file__).resolve().parents[2]
    / "sample_videos"
    / "sample_01_english_lecture.mp4"
)


def test_account_deletion_removes_all_files_and_invalidates_session(test_env):
    client = register_verify_and_login(test_env, "goodbye@example.com")
    raw_bytes = SAMPLE_MP4.read_bytes()

    _pid, complete_resp = _upload_bytes_via_presigned(
        client,
        filename="my_private_talk.mp4",
        data=raw_bytes,
        title="Delete Me",
    )
    assert complete_resp.status_code == 200

    storage_dir: Path = test_env["storage_dir"]
    assert len([p for p in (storage_dir / "objects").rglob("*") if p.is_file()]) == 1

    del_resp = client.delete("/api/auth/account", headers=csrf_headers(client))
    assert del_resp.status_code == 200

    # Physical media file must be deleted
    assert [p for p in (storage_dir / "objects").rglob("*") if p.is_file()] == []

    # Session is gone and login no longer works
    assert client.get("/api/auth/me").status_code == 401
    assert (
        client.post(
            "/api/auth/login",
            json={
                "email": "goodbye@example.com",
                "password": "StrongPass123!",
                "turnstile_token": "test-valid-turnstile-token",
            },
        ).status_code
        == 401
    )
