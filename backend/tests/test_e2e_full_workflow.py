"""Phase 6 end-to-end backend smoke test covering security headers, auth, upload, processing, export, billing, cleanup, and logout."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import csrf_headers, register_verify_and_login
from test_clips_editor_and_export import _SingleClipProvider
from test_projects_and_uploads import _upload_bytes_via_presigned

from kaatlo_api.config import Settings
from kaatlo_api.db import create_session_factory
from kaatlo_api.main import create_app
from kaatlo_api.services.processing import run_processing_pipeline

SAMPLE_EN_MP4 = (
    Path(__file__).resolve().parents[2]
    / "sample_videos"
    / "sample_01_english_lecture.mp4"
)


def test_production_startup_rejects_default_secret_key():
    weak_settings = Settings(
        APP_ENV="production",
        SECRET_KEY="dev-only-change-this-secret-key-before-production",
        _env_file=None,
    )
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app(weak_settings)


def test_full_end_to_end_user_workflow(test_env):
    anon_client = test_env["client"]

    # 1. Health endpoint + hardened security headers
    health = anon_client.get("/api/health")
    assert health.status_code == 200
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "DENY"
    assert health.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in health.headers["Permissions-Policy"]

    # 2. Register, verify email, and log in
    client = register_verify_and_login(
        test_env,
        email="e2e_creator@example.com",
        full_name="Zainab Tariq",
    )
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "e2e_creator@example.com"

    # 3. Initial Free plan balance is 30.0 minutes
    initial_summary = client.get("/api/billing/summary")
    assert initial_summary.status_code == 200
    assert initial_summary.json()["plan_tier"] == "free"
    assert initial_summary.json()["total_remaining_minutes"] == 30.0

    # 4. Presigned multipart upload + real ffprobe inspection
    project_id, complete_resp = _upload_bytes_via_presigned(
        client,
        filename="sample_01_english_lecture.mp4",
        data=SAMPLE_EN_MP4.read_bytes(),
        title="E2E Cognitive Lecture",
    )
    assert complete_resp.status_code == 200
    assert complete_resp.json()["status"] == "Uploaded"

    # 5. Process video -> generates clip + creates UsageRecord deduction
    _engine, session_factory = create_session_factory(test_env["settings"])
    status_after = run_processing_pipeline(
        project_id=project_id,
        session_factory=session_factory,
        storage=test_env["storage"],
        settings=test_env["settings"],
        provider_override=_SingleClipProvider(),
    )
    assert status_after == "Completed"

    after_summary = client.get("/api/billing/summary").json()
    assert len(after_summary["usage_records"]) == 1
    assert after_summary["total_remaining_minutes"] < 30.0

    # 6. Edit clip captions/trim + export 1080x1920 MP4 + SRT + VTT
    clips = client.get(f"/api/projects/{project_id}/clips").json()["clips"]
    assert len(clips) == 1
    clip_id = clips[0]["id"]

    patch_resp = client.patch(
        f"/api/projects/{project_id}/clips/{clip_id}",
        json={
            "title": "E2E Edited Short",
            "start_seconds": 0.5,
            "end_seconds": 8.5,
            "captions_json": [
                {"start": 0.2, "end": 4.0, "text": "E2E VERIFIED CAPTION"}
            ],
        },
        headers=csrf_headers(client),
    )
    assert patch_resp.status_code == 200

    export_resp = client.post(
        f"/api/projects/{project_id}/clips/{clip_id}/export",
        headers=csrf_headers(client),
    )
    assert export_resp.status_code == 200
    export_payload = export_resp.json()
    assert export_payload["export_meta"]["width"] == 1080
    assert export_payload["export_meta"]["height"] == 1920

    assert client.get(f"{export_payload['clip']['video_url']}&download=1").status_code == 200
    srt_dl = client.get(export_payload["clip"]["srt_url"])
    assert srt_dl.status_code == 200
    assert "E2E VERIFIED CAPTION" in srt_dl.text
    assert client.get(export_payload["clip"]["vtt_url"]).status_code == 200

    # 7. Unconfigured payment checkout returns 503; impact application saves pending_review
    checkout = client.post(
        "/api/billing/checkout",
        json={"target_plan": "creator", "currency": "USD"},
        headers=csrf_headers(client),
    )
    assert checkout.status_code == 503

    impact = client.post(
        "/api/billing/impact-applications",
        json={
            "full_name": "Zainab Tariq",
            "email": "e2e_creator@example.com",
            "role": "educator",
            "organization": "Open Learning PK",
            "use_case": "Weekly Urdu/English science summaries for university students.",
        },
        headers=csrf_headers(client),
    )
    assert impact.status_code == 201
    assert impact.json()["status"] == "pending_review"

    # 8. Delete project and verify zero physical objects linger on disk
    deleted = client.delete(
        f"/api/projects/{project_id}",
        headers=csrf_headers(client),
    )
    assert deleted.status_code == 200
    storage_dir: Path = test_env["storage_dir"]
    remaining_files = [p for p in (storage_dir / "objects").rglob("*") if p.is_file()]
    assert remaining_files == []

    # 9. Logout clears cookies -> subsequent /me fails with 401
    logout = client.post("/api/auth/logout", headers=csrf_headers(client))
    assert logout.status_code == 200
    assert client.get("/api/auth/me").status_code == 401
