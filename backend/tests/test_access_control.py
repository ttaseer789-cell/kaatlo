"""Automated per-user isolation tests: User B can never read, rename, complete, abort, or delete User A's data."""

from __future__ import annotations

from pathlib import Path

from conftest import csrf_headers, register_verify_and_login
from test_projects_and_uploads import _upload_bytes_via_presigned

SAMPLE_MP4 = (
    Path(__file__).resolve().parents[2]
    / "sample_videos"
    / "sample_01_english_lecture.mp4"
)


def test_cross_user_access_is_strictly_blocked(test_env):
    user_a = register_verify_and_login(test_env, "owner@example.com", "Owner A")
    user_b = register_verify_and_login(test_env, "other@example.com", "Other B")

    raw_bytes = SAMPLE_MP4.read_bytes()
    project_id, complete_resp = _upload_bytes_via_presigned(
        user_a,
        filename="owner_lecture.mp4",
        data=raw_bytes,
        title="Private Owner Lecture",
    )
    assert complete_resp.status_code == 200

    # User B sees zero projects in list
    b_list = user_b.get("/api/projects")
    assert b_list.status_code == 200
    assert b_list.json()["projects"] == []

    # User B cannot read User A's project
    assert user_b.get(f"/api/projects/{project_id}").status_code == 404

    # User B cannot rename User A's project
    assert (
        user_b.patch(
            f"/api/projects/{project_id}",
            json={"title": "Hacked"},
            headers=csrf_headers(user_b),
        ).status_code
        == 404
    )

    # User B cannot delete User A's project
    assert (
        user_b.delete(
            f"/api/projects/{project_id}",
            headers=csrf_headers(user_b),
        ).status_code
        == 404
    )

    # User B cannot complete or abort User A's upload
    assert (
        user_b.post(
            f"/api/uploads/{project_id}/complete",
            json={"parts": [{"part_number": 1, "etag": "fake"}]},
            headers=csrf_headers(user_b),
        ).status_code
        == 404
    )
    assert (
        user_b.post(
            f"/api/uploads/{project_id}/abort",
            headers=csrf_headers(user_b),
        ).status_code
        == 404
    )

    # User A's project and file are still intact
    a_proj = user_a.get(f"/api/projects/{project_id}")
    assert a_proj.status_code == 200
    assert a_proj.json()["title"] == "Private Owner Lecture"
