"""Tests for Phase 3 AI processing pipeline, status progression, retries, idempotency, and isolation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import csrf_headers, register_verify_and_login
from test_projects_and_uploads import _upload_bytes_via_presigned

from kaatlo_api.db import create_session_factory
from kaatlo_api.models import Project
from kaatlo_api.services.processing import run_processing_pipeline
from kaatlo_pipeline.providers.base import AnalysisProvider

SAMPLE_MP4 = (
    Path(__file__).resolve().parents[2]
    / "sample_videos"
    / "sample_01_english_lecture.mp4"
)


class _TestRankingProvider(AnalysisProvider):
    """Deterministic test AnalysisProvider for end-to-end Whisper -> Clip MP4 verification."""

    @property
    def name(self) -> str:
        return "test_provider"

    @property
    def model(self) -> str:
        return "test-model-v1"

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        if "context-safety reviewer" in system_prompt.lower():
            return json.dumps(
                {
                    "checks": [
                        {
                            "clip_id": "clip-01",
                            "context_risk": "none",
                            "reason": "Opens and closes cleanly on complete study science advice.",
                            "suggested_fix": None,
                            "suggested_sentence_start_idx": None,
                            "suggested_sentence_end_idx": None,
                        }
                    ]
                }
            )
        return json.dumps(
            {
                "clips": [
                    {
                        "title": "Why Active Recall Beats Rereading",
                        "sentence_start_idx": 0,
                        "sentence_end_idx": 2,
                        "scores": {
                            "standalone_clarity": 90,
                            "thought_completeness": 92,
                            "honest_hook": 84,
                            "usefulness": 94,
                            "storytelling": 80,
                            "conversational_flow": 88,
                        },
                        "selection_reason": "Explains why familiarity from rereading differs from real memory.",
                        "key_takeaway": "Test yourself with active recall instead of passive rereading.",
                    }
                ]
            }
        )


def test_full_pipeline_status_progression_clips_and_real_deletion(test_env):
    raw_bytes = SAMPLE_MP4.read_bytes()
    client = register_verify_and_login(test_env, "phase3_ok@example.com")

    project_id, complete_resp = _upload_bytes_via_presigned(
        client,
        filename="sample_01_english_lecture.mp4",
        data=raw_bytes,
        title="Study Skills Talk",
    )
    assert complete_resp.status_code == 200

    # Queue it via API endpoint
    proc_resp = client.post(
        f"/api/projects/{project_id}/process",
        headers=csrf_headers(client),
    )
    # Note: TestClient runs background thread unless we test run_processing_pipeline directly;
    # here REDIS_URL is unset, so let's verify status history and deterministic synchronous run cleanly:
    assert proc_resp.status_code == 200

    _engine, session_factory = create_session_factory(test_env["settings"])
    # Run synchronously with injected test provider to verify exact stages, clips, and idempotency
    result = run_processing_pipeline(
        project_id=project_id,
        session_factory=session_factory,
        storage=test_env["storage"],
        settings=test_env["settings"],
        provider_override=_TestRankingProvider(),
    )
    assert result == "Completed"

    proj_resp = client.get(f"/api/projects/{project_id}")
    assert proj_resp.status_code == 200
    proj_data = proj_resp.json()
    assert proj_data["status"] == "Completed"
    assert proj_data["detected_language"] == "en"
    assert proj_data["ai_provider_used"] == "test_provider"
    assert proj_data["clips_count"] == 1

    statuses = [step["status"] for step in proj_data["status_history"]]
    assert "Uploaded" in statuses
    assert "Queued" in statuses
    assert "Transcribing" in statuses
    assert "Analyzing" in statuses
    assert "Generating Clips" in statuses
    assert statuses[-1] == "Completed"

    # Fetch clips and verify signed MP4/SRT/VTT downloads work
    clips_resp = client.get(f"/api/projects/{project_id}/clips")
    assert clips_resp.status_code == 200
    clips = clips_resp.json()["clips"]
    assert len(clips) == 1
    clip = clips[0]
    assert clip["value_score"] > 80.0
    assert clip["context_risk"] == "none"

    mp4_dl = client.get(clip["video_url"])
    assert mp4_dl.status_code == 200
    assert len(mp4_dl.content) > 10_000

    srt_dl = client.get(clip["srt_url"])
    assert srt_dl.status_code == 200
    assert "00:00:00,000 -->" in srt_dl.text

    vtt_dl = client.get(clip["vtt_url"])
    assert vtt_dl.status_code == 200
    assert vtt_dl.text.startswith("WEBVTT")

    # Deleting project must remove source video AND all generated clip MP4/SRT/VTT files
    del_resp = client.delete(f"/api/projects/{project_id}", headers=csrf_headers(client))
    assert del_resp.status_code == 200
    storage_dir: Path = test_env["storage_dir"]
    assert [p for p in (storage_dir / "objects").rglob("*") if p.is_file()] == []


def test_forced_failure_and_idempotent_retry_never_duplicates_clips(test_env):
    raw_bytes = SAMPLE_MP4.read_bytes()
    client = register_verify_and_login(test_env, "retry_user@example.com")

    project_id, complete_resp = _upload_bytes_via_presigned(
        client,
        filename="sample_01_english_lecture.mp4",
        data=raw_bytes,
        title="Retry Test",
    )
    assert complete_resp.status_code == 200

    _engine, session_factory = create_session_factory(test_env["settings"])

    # Force failure at Analyzing stage (after Transcribing succeeds)
    with pytest.raises(RuntimeError, match="Simulated failure"):
        run_processing_pipeline(
            project_id=project_id,
            session_factory=session_factory,
            storage=test_env["storage"],
            settings=test_env["settings"],
            provider_override=_TestRankingProvider(),
            fail_at_stage="Analyzing",
        )

    failed_proj = client.get(f"/api/projects/{project_id}").json()
    assert failed_proj["status"] == "Failed"
    assert "Simulated failure" in failed_proj["error_message"]
    assert failed_proj["detected_language"] == "en"
    assert failed_proj["clips_count"] == 0

    # Verify transcript was cached so retry skips redundant transcription
    db = session_factory()
    try:
        db_proj = db.get(Project, project_id)
        assert db_proj is not None and db_proj.transcript_json is not None
        first_transcribe_sec = db_proj.transcription_seconds
    finally:
        db.close()

    # Retry succeeds and produces 1 clip
    result = run_processing_pipeline(
        project_id=project_id,
        session_factory=session_factory,
        storage=test_env["storage"],
        settings=test_env["settings"],
        provider_override=_TestRankingProvider(),
    )
    assert result == "Completed"
    assert len(client.get(f"/api/projects/{project_id}/clips").json()["clips"]) == 1

    # Running a second time (simulating duplicate retry) must still have exactly 1 clip, not 2
    result_2 = run_processing_pipeline(
        project_id=project_id,
        session_factory=session_factory,
        storage=test_env["storage"],
        settings=test_env["settings"],
        provider_override=_TestRankingProvider(),
    )
    assert result_2 == "Completed"
    clips_after = client.get(f"/api/projects/{project_id}/clips").json()["clips"]
    assert len(clips_after) == 1

    db = session_factory()
    try:
        db_proj = db.get(Project, project_id)
        assert db_proj is not None
        assert db_proj.transcription_seconds == first_transcribe_sec
        assert db_proj.processing_attempts == 3
    finally:
        db.close()


def test_unconfigured_ai_provider_fails_honestly_without_fabricating_clips(test_env, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("OPENAI_COMPAT_BASE_URL", "")
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")

    raw_bytes = SAMPLE_MP4.read_bytes()
    client = register_verify_and_login(test_env, "honest@example.com")
    project_id, _ = _upload_bytes_via_presigned(
        client,
        filename="sample_01_english_lecture.mp4",
        data=raw_bytes,
    )

    _engine, session_factory = create_session_factory(test_env["settings"])
    result = run_processing_pipeline(
        project_id=project_id,
        session_factory=session_factory,
        storage=test_env["storage"],
        settings=test_env["settings"],
    )
    assert result == "Failed"

    proj = client.get(f"/api/projects/{project_id}").json()
    assert proj["status"] == "Failed"
    assert "AI analysis is not configured" in proj["error_message"]
    assert proj["clips_count"] == 0
    assert client.get(f"/api/projects/{project_id}/clips").json()["clips"] == []


def test_cross_user_isolation_on_process_retry_and_clips(test_env):
    owner = register_verify_and_login(test_env, "owner_p3@example.com")
    other = register_verify_and_login(test_env, "other_p3@example.com")

    project_id, _ = _upload_bytes_via_presigned(
        owner,
        filename="sample_01_english_lecture.mp4",
        data=SAMPLE_MP4.read_bytes(),
    )

    assert (
        other.post(f"/api/projects/{project_id}/process", headers=csrf_headers(other)).status_code
        == 404
    )
    assert (
        other.post(f"/api/projects/{project_id}/retry", headers=csrf_headers(other)).status_code
        == 404
    )
    assert other.get(f"/api/projects/{project_id}/clips").status_code == 404
