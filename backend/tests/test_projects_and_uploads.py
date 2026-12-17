"""Tests for multipart upload, real ffprobe validation, project CRUD, and real storage deletion."""

from __future__ import annotations

from pathlib import Path

from conftest import csrf_headers, register_verify_and_login

SAMPLE_MP4 = (
    Path(__file__).resolve().parents[2]
    / "sample_videos"
    / "sample_01_english_lecture.mp4"
)


def _upload_bytes_via_presigned(client, filename: str, data: bytes, title: str | None = None):
    init_resp = client.post(
        "/api/uploads/initiate",
        json={
            "filename": filename,
            "content_type": "video/mp4",
            "file_size_bytes": len(data),
            "title": title,
            "language_preference": "en",
            "ownership_confirmed": True,
        },
        headers=csrf_headers(client),
    )
    assert init_resp.status_code == 201, init_resp.text
    init_payload = init_resp.json()
    part_size = init_payload["part_size_bytes"]
    completed_parts = []

    for part in init_payload["parts"]:
        idx = part["part_number"]
        chunk = data[(idx - 1) * part_size : idx * part_size]
        put_resp = client.put(part["url"], content=chunk)
        assert put_resp.status_code == 200, put_resp.text
        completed_parts.append(
            {"part_number": idx, "etag": put_resp.json()["etag"]}
        )

    complete_resp = client.post(
        f"/api/uploads/{init_payload['project_id']}/complete",
        json={"parts": completed_parts, "auto_process": False},
        headers=csrf_headers(client),
    )
    return init_payload["project_id"], complete_resp


def test_real_mp4_upload_ffprobe_rename_and_real_delete(test_env):
    assert SAMPLE_MP4.exists(), f"Missing sample video: {SAMPLE_MP4}"
    raw_bytes = SAMPLE_MP4.read_bytes()
    client = register_verify_and_login(test_env, "creator@example.com")

    project_id, complete_resp = _upload_bytes_via_presigned(
        client,
        filename="sample_01_english_lecture.mp4",
        data=raw_bytes,
        title="Cognitive Science Lecture",
    )
    assert complete_resp.status_code == 200, complete_resp.text
    proj = complete_resp.json()
    assert proj["status"] == "Uploaded"
    assert proj["video_width"] == 1280
    assert proj["video_height"] == 720
    assert proj["duration_seconds"] > 25.0
    assert proj["preview_url"]

    # Signed download URL serves real bytes
    dl = client.get(proj["preview_url"])
    assert dl.status_code == 200
    assert len(dl.content) == len(raw_bytes)

    # Confirm physical file exists inside local storage before deletion
    storage_dir: Path = test_env["storage_dir"]
    stored_files = [p for p in (storage_dir / "objects").rglob("*") if p.is_file()]
    assert len(stored_files) == 1

    # Search & filter projects
    listed = client.get("/api/projects", params={"search": "Cognitive", "status": "Uploaded"})
    assert listed.status_code == 200
    assert len(listed.json()["projects"]) == 1

    # Rename project
    renamed = client.patch(
        f"/api/projects/{project_id}",
        json={"title": "Renamed Lecture"},
        headers=csrf_headers(client),
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Renamed Lecture"

    # Delete project -> must remove physical file on disk
    deleted = client.delete(
        f"/api/projects/{project_id}",
        headers=csrf_headers(client),
    )
    assert deleted.status_code == 200

    remaining_files = [p for p in (storage_dir / "objects").rglob("*") if p.is_file()]
    assert remaining_files == []
    assert client.get(f"/api/projects/{project_id}").status_code == 404


def test_corrupt_fake_mp4_is_rejected_by_ffprobe_and_deleted(test_env):
    client = register_verify_and_login(test_env, "badfile@example.com")
    fake_mp4 = b"NOT_A_REAL_MP4_HEADER_JUST_TEXT" * 200

    _project_id, complete_resp = _upload_bytes_via_presigned(
        client,
        filename="fake_video.mp4",
        data=fake_mp4,
    )
    assert complete_resp.status_code == 422

    # Rejected file must not linger on disk or in project list
    storage_dir: Path = test_env["storage_dir"]
    assert [p for p in (storage_dir / "objects").rglob("*") if p.is_file()] == []
    assert client.get("/api/projects").json()["projects"] == []


def test_rejects_youtube_or_non_video_extensions_and_unconfirmed_ownership(test_env):
    client = register_verify_and_login(test_env, "rules@example.com")

    bad_ext = client.post(
        "/api/uploads/initiate",
        json={
            "filename": "notes.txt",
            "content_type": "video/mp4",
            "file_size_bytes": 1000,
            "ownership_confirmed": True,
        },
        headers=csrf_headers(client),
    )
    assert bad_ext.status_code == 400

    no_perm = client.post(
        "/api/uploads/initiate",
        json={
            "filename": "talk.mp4",
            "content_type": "video/mp4",
            "file_size_bytes": 1000,
            "ownership_confirmed": False,
        },
        headers=csrf_headers(client),
    )
    assert no_perm.status_code == 400
