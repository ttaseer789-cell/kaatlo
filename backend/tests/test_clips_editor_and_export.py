"""Tests for Phase 4 clip detail, caption/trim editing, RTL Urdu burn-in, real MP4 export, and isolation."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from conftest import csrf_headers, register_verify_and_login
from test_projects_and_uploads import _upload_bytes_via_presigned

from kaatlo_api.db import create_session_factory
from kaatlo_api.services.media_probe import resolve_ffmpeg_binary
from kaatlo_api.services.processing import run_processing_pipeline
from kaatlo_pipeline.providers.base import AnalysisProvider

SAMPLE_EN_MP4 = (
    Path(__file__).resolve().parents[2]
    / "sample_videos"
    / "sample_01_english_lecture.mp4"
)
SAMPLE_UR_MP4 = (
    Path(__file__).resolve().parents[2]
    / "sample_videos"
    / "sample_03_urdu_explainer.mp4"
)


class _SingleClipProvider(AnalysisProvider):
    @property
    def name(self) -> str:
        return "test_provider"

    @property
    def model(self) -> str:
        return "test-model"

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        if "context-safety reviewer" in system_prompt.lower():
            return json.dumps(
                {
                    "checks": [
                        {
                            "clip_id": "clip-01",
                            "context_risk": "none",
                            "reason": "Complete self-contained thought.",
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
                        "title": "Core Lesson Clip",
                        "sentence_start_idx": 0,
                        "sentence_end_idx": 0,
                        "scores": {
                            "standalone_clarity": 88,
                            "thought_completeness": 90,
                            "honest_hook": 82,
                            "usefulness": 91,
                            "storytelling": 80,
                            "conversational_flow": 86,
                        },
                        "selection_reason": "Clear complete explanation.",
                        "key_takeaway": "Understand core fundamentals first.",
                    }
                ]
            }
        )


def test_edit_trim_and_export_english_clip(test_env):
    client = register_verify_and_login(test_env, "editor_en@example.com")
    project_id, _ = _upload_bytes_via_presigned(
        client,
        filename="sample_01_english_lecture.mp4",
        data=SAMPLE_EN_MP4.read_bytes(),
        title="Study Lecture",
    )

    _engine, session_factory = create_session_factory(test_env["settings"])
    assert (
        run_processing_pipeline(
            project_id=project_id,
            session_factory=session_factory,
            storage=test_env["storage"],
            settings=test_env["settings"],
            provider_override=_SingleClipProvider(),
        )
        == "Completed"
    )

    clips = client.get(f"/api/projects/{project_id}/clips").json()["clips"]
    clip_id = clips[0]["id"]

    # Fetch detail
    detail = client.get(f"/api/projects/{project_id}/clips/{clip_id}")
    assert detail.status_code == 200
    assert detail.json()["project_title"] == "Study Lecture"

    # PATCH edited caption cues, trim range (1.0s..10.0s), style, takeaway & end card
    patch_resp = client.patch(
        f"/api/projects/{project_id}/clips/{clip_id}",
        json={
            "title": "Edited Active Recall Clip",
            "start_seconds": 1.0,
            "end_seconds": 10.0,
            "captions_json": [
                {"start": 0.2, "end": 4.2, "text": "CUSTOM EDITED CAPTION ONE"},
                {"start": 4.5, "end": 8.5, "text": "CUSTOM EDITED CAPTION TWO"},
            ],
            "caption_style": {
                "preset": "clean_outline",
                "font_size": 62,
                "primary_color": "#FFFFFF",
                "background_color": "#0F172A",
                "background_opacity": 0.85,
                "outline_color": "#0F172A",
                "outline_width": 4,
                "position": "center",
                "rtl_override": None,
            },
            "key_takeaway": "Edited student takeaway line.",
            "end_card_text": "Watch full lecture on Kaatlo",
        },
        headers=csrf_headers(client),
    )
    assert patch_resp.status_code == 200, patch_resp.text
    assert patch_resp.json()["duration_seconds"] == 9.0

    # Export real 9:16 MP4 + SRT + VTT
    export_resp = client.post(
        f"/api/projects/{project_id}/clips/{clip_id}/export",
        headers=csrf_headers(client),
    )
    assert export_resp.status_code == 200, export_resp.text
    payload = export_resp.json()
    meta = payload["export_meta"]
    assert meta["width"] == 1080
    assert meta["height"] == 1920
    assert 8.5 <= meta["duration_seconds"] <= 9.5
    assert meta["watermarked"] is True

    # Download exported MP4, SRT, and VTT and verify edited captions appear
    mp4_dl = client.get(f"{payload['clip']['video_url']}&download=1")
    assert mp4_dl.status_code == 200
    assert mp4_dl.headers["content-type"].startswith("video/mp4")
    assert len(mp4_dl.content) > 10_000

    srt_dl = client.get(payload["clip"]["srt_url"])
    assert srt_dl.status_code == 200
    assert "CUSTOM EDITED CAPTION ONE" in srt_dl.text

    vtt_dl = client.get(payload["clip"]["vtt_url"])
    assert vtt_dl.status_code == 200
    assert "CUSTOM EDITED CAPTION TWO" in vtt_dl.text

    # All media URLs must be relative same-origin paths (no hardcoded 127.0.0.1)
    assert payload["clip"]["video_url"].startswith("/api/")
    assert payload["clip"]["srt_url"].startswith("/api/")
    assert payload["clip"]["vtt_url"].startswith("/api/")
    assert payload["clip"]["source_video_url"].startswith("/api/")
    assert "127.0.0.1" not in payload["clip"]["video_url"]

    # Switch framing_mode to explicit FIT -> persist & export with manual_fit_blur
    fit_patch = client.patch(
        f"/api/projects/{project_id}/clips/{clip_id}",
        json={"framing_mode": "fit"},
        headers=csrf_headers(client),
    )
    assert fit_patch.status_code == 200
    assert fit_patch.json()["framing_mode"] == "fit"

    fit_export = client.post(
        f"/api/projects/{project_id}/clips/{clip_id}/export",
        headers=csrf_headers(client),
    )
    assert fit_export.status_code == 200
    assert fit_export.json()["export_meta"]["crop_strategy"] == "manual_fit_blur"
    assert fit_export.json()["export_meta"]["width"] == 1080
    assert fit_export.json()["export_meta"]["height"] == 1920

    # Switch framing_mode to explicit FILL -> persist & export with manual_fill_*
    fill_patch = client.patch(
        f"/api/projects/{project_id}/clips/{clip_id}",
        json={"framing_mode": "fill"},
        headers=csrf_headers(client),
    )
    assert fill_patch.status_code == 200
    assert fill_patch.json()["framing_mode"] == "fill"

    fill_export = client.post(
        f"/api/projects/{project_id}/clips/{clip_id}/export",
        headers=csrf_headers(client),
    )
    assert fill_export.status_code == 200
    assert fill_export.json()["export_meta"]["crop_strategy"].startswith("manual_fill_")


def test_edit_and_export_urdu_rtl_clip(test_env, tmp_path: Path):
    client = register_verify_and_login(test_env, "editor_ur@example.com")

    init_resp = client.post(
        "/api/uploads/initiate",
        json={
            "filename": "sample_03_urdu_explainer.mp4",
            "content_type": "video/mp4",
            "file_size_bytes": SAMPLE_UR_MP4.stat().st_size,
            "title": "Urdu Foundations Talk",
            "language_preference": "ur",
            "ownership_confirmed": True,
        },
        headers=csrf_headers(client),
    )
    assert init_resp.status_code == 201
    init_data = init_resp.json()
    raw = SAMPLE_UR_MP4.read_bytes()
    part_size = init_data["part_size_bytes"]
    parts = []
    for p in init_data["parts"]:
        idx = p["part_number"]
        put_r = client.put(p["url"], content=raw[(idx - 1) * part_size : idx * part_size])
        assert put_r.status_code == 200
        parts.append({"part_number": idx, "etag": put_r.json()["etag"]})

    comp = client.post(
        f"/api/uploads/{init_data['project_id']}/complete",
        json={"parts": parts, "auto_process": False},
        headers=csrf_headers(client),
    )
    assert comp.status_code == 200
    project_id = init_data["project_id"]

    _engine, session_factory = create_session_factory(test_env["settings"])
    assert (
        run_processing_pipeline(
            project_id=project_id,
            session_factory=session_factory,
            storage=test_env["storage"],
            settings=test_env["settings"],
            provider_override=_SingleClipProvider(),
        )
        == "Completed"
    )

    clip_id = client.get(f"/api/projects/{project_id}/clips").json()["clips"][0]["id"]

    # Edit captions with authentic Urdu RTL text and RTL override
    patch_resp = client.patch(
        f"/api/projects/{project_id}/clips/{clip_id}",
        json={
            "start_seconds": 0.0,
            "end_seconds": 8.0,
            "captions_json": [
                {"start": 0.2, "end": 4.0, "text": "پہلے بنیادی اصول مضبوط کریں،"},
                {"start": 4.2, "end": 7.5, "text": "پھر نئے فریم ورکس سیکھیں۔"},
            ],
            "caption_style": {
                "preset": "high_contrast_box",
                "font_size": 58,
                "primary_color": "#FFFFFF",
                "background_color": "#0F172A",
                "background_opacity": 0.85,
                "outline_color": "#0F172A",
                "outline_width": 3,
                "position": "bottom",
                "rtl_override": True,
            },
            "end_card_text": "مکمل ویڈیو دیکھیں",
        },
        headers=csrf_headers(client),
    )
    assert patch_resp.status_code == 200

    export_resp = client.post(
        f"/api/projects/{project_id}/clips/{clip_id}/export",
        headers=csrf_headers(client),
    )
    assert export_resp.status_code == 200, export_resp.text
    meta = export_resp.json()["export_meta"]
    assert meta["is_rtl"] is True
    assert meta["width"] == 1080
    assert meta["height"] == 1920

    srt_dl = client.get(export_resp.json()["clip"]["srt_url"])
    assert "پہلے بنیادی اصول مضبوط کریں" in srt_dl.text

    # Verify exported MP4 decodes a frame cleanly with FFmpeg
    mp4_bytes = client.get(export_resp.json()["clip"]["video_url"]).content
    local_mp4 = tmp_path / "urdu_exported.mp4"
    local_frame = tmp_path / "urdu_frame.png"
    local_mp4.write_bytes(mp4_bytes)
    ffmpeg_bin = resolve_ffmpeg_binary(test_env["settings"])
    subprocess.run(
        [ffmpeg_bin, "-y", "-ss", "2", "-i", str(local_mp4), "-frames:v", "1", str(local_frame)],
        check=True,
        capture_output=True,
    )
    assert local_frame.exists() and local_frame.stat().st_size > 1000


def test_trim_validation_and_cross_user_clip_isolation(test_env):
    owner = register_verify_and_login(test_env, "clip_owner@example.com")
    other = register_verify_and_login(test_env, "clip_other@example.com")

    project_id, _ = _upload_bytes_via_presigned(
        owner,
        filename="sample_01_english_lecture.mp4",
        data=SAMPLE_EN_MP4.read_bytes(),
    )
    _engine, session_factory = create_session_factory(test_env["settings"])
    run_processing_pipeline(
        project_id=project_id,
        session_factory=session_factory,
        storage=test_env["storage"],
        settings=test_env["settings"],
        provider_override=_SingleClipProvider(),
    )
    clip_id = owner.get(f"/api/projects/{project_id}/clips").json()["clips"][0]["id"]

    # Invalid trim bounds
    bad_trim = owner.patch(
        f"/api/projects/{project_id}/clips/{clip_id}",
        json={"start_seconds": 12.0, "end_seconds": 10.0},
        headers=csrf_headers(owner),
    )
    assert bad_trim.status_code == 400

    too_long = owner.patch(
        f"/api/projects/{project_id}/clips/{clip_id}",
        json={"start_seconds": 0.0, "end_seconds": 500.0},
        headers=csrf_headers(owner),
    )
    assert too_long.status_code == 400

    # Cross-user isolation
    assert other.get(f"/api/projects/{project_id}/clips/{clip_id}").status_code == 404
    assert (
        other.patch(
            f"/api/projects/{project_id}/clips/{clip_id}",
            json={"title": "Hijacked"},
            headers=csrf_headers(other),
        ).status_code
        == 404
    )
    assert (
        other.post(
            f"/api/projects/{project_id}/clips/{clip_id}/export",
            headers=csrf_headers(other),
        ).status_code
        == 404
    )


def test_multilingual_utf8_cues_save_reload_and_script_font_resolution(test_env, tmp_path: Path):
    from kaatlo_pipeline.captions import CaptionCue as PipelineCue, write_ass

    client = register_verify_and_login(test_env, "multilang_utf8@example.com")
    project_id, _ = _upload_bytes_via_presigned(
        client,
        filename="sample_01_english_lecture.mp4",
        data=SAMPLE_EN_MP4.read_bytes(),
        title="Multilingual Cue Persistence",
    )

    _engine, session_factory = create_session_factory(test_env["settings"])
    assert (
        run_processing_pipeline(
            project_id=project_id,
            session_factory=session_factory,
            storage=test_env["storage"],
            settings=test_env["settings"],
            provider_override=_SingleClipProvider(),
        )
        == "Completed"
    )
    clip_id = client.get(f"/api/projects/{project_id}/clips").json()["clips"][0]["id"]

    edited_cues = [
        {"start": 0.0, "end": 2.1, "text": "پہلے بنیادی اصول مضبوط کریں۔"},
        {"start": 2.4, "end": 4.8, "text": "مرحبا بكم في هذا الدرس"},
        {"start": 5.0, "end": 7.2, "text": "पहले बुनियादी सिद्धांत सीखें।"},
        {"start": 7.4, "end": 9.5, "text": "Clear English takeaway"},
    ]
    patch_resp = client.patch(
        f"/api/projects/{project_id}/clips/{clip_id}",
        json={"captions_json": edited_cues},
        headers=csrf_headers(client),
    )
    assert patch_resp.status_code == 200, patch_resp.text

    # Reload from backend and assert exact UTF-8 strings and timestamps persist cleanly
    reloaded = client.get(f"/api/projects/{project_id}/clips/{clip_id}")
    assert reloaded.status_code == 200
    assert reloaded.json()["captions_json"] == edited_cues

    # Verify ASS script/font auto-detection even when source language_code="en"
    _ur_ass, ur_font, ur_rtl = write_ass(
        cues=[PipelineCue(start=0.0, end=2.1, text="پہلے بنیادی اصول مضبوط کریں۔")],
        output_path=tmp_path / "ur.ass",
        clip_duration=5.0,
        language_code="en",
    )
    assert ur_rtl is True
    assert any(tok in ur_font.lower() for tok in ("urdu", "arabic", "tahoma", "arial"))

    _ar_ass, ar_font, ar_rtl = write_ass(
        cues=[PipelineCue(start=0.0, end=2.1, text="مرحبا بكم في هذا الدرس")],
        output_path=tmp_path / "ar.ass",
        clip_duration=5.0,
        language_code="en",
    )
    assert ar_rtl is True
    assert any(tok in ar_font.lower() for tok in ("arabic", "tahoma", "arial"))

    _hi_ass, hi_font, hi_rtl = write_ass(
        cues=[PipelineCue(start=0.0, end=2.1, text="पहले बुनियादी सिद्धांत सीखें।")],
        output_path=tmp_path / "hi.ass",
        clip_duration=5.0,
        language_code="en",
    )
    assert hi_rtl is False
    assert any(tok in hi_font.lower() for tok in ("devanagari", "nirmala", "arial"))


def test_detected_language_and_confidence_persist_without_being_overwritten_by_preference(
    test_env, monkeypatch
):
    from kaatlo_pipeline.models import SentenceUnit, TranscriptResult, WordTimestamp

    client = register_verify_and_login(test_env, "lang_persist@example.com")

    init_resp = client.post(
        "/api/uploads/initiate",
        json={
            "filename": "sample_03_urdu_explainer.mp4",
            "content_type": "video/mp4",
            "file_size_bytes": SAMPLE_UR_MP4.stat().st_size,
            "title": "Urdu Selected As Arabic",
            "language_preference": "ar",
            "ownership_confirmed": True,
        },
        headers=csrf_headers(client),
    )
    assert init_resp.status_code == 201
    init_data = init_resp.json()
    raw = SAMPLE_UR_MP4.read_bytes()
    part_size = init_data["part_size_bytes"]
    parts = []
    for p in init_data["parts"]:
        idx = p["part_number"]
        put_r = client.put(p["url"], content=raw[(idx - 1) * part_size : idx * part_size])
        assert put_r.status_code == 200
        parts.append({"part_number": idx, "etag": put_r.json()["etag"]})

    comp = client.post(
        f"/api/uploads/{init_data['project_id']}/complete",
        json={"parts": parts, "auto_process": False},
        headers=csrf_headers(client),
    )
    assert comp.status_code == 200
    project_id = init_data["project_id"]

    # Simulate ASR detecting Urdu (0.91) despite project preference='ar'
    fake_words = [
        WordTimestamp(word="پہلے", start=0.0, end=1.0, probability=0.92),
        WordTimestamp(word="اصول", start=1.1, end=2.2, probability=0.90),
    ]
    fake_transcript = TranscriptResult(
        language="ur",
        language_probability=0.91,
        low_confidence_warning=(
            "Selected language 'ar' conflicted with detected speech 'ur' (91% confidence); "
            "transcribed using detected language 'ur' to prevent garbled captions."
        ),
        duration_seconds=8.0,
        words=fake_words,
        sentences=[
            SentenceUnit(
                index=0,
                text="پہلے اصول",
                start=0.0,
                end=2.2,
                words=fake_words,
                avg_probability=0.91,
            )
        ],
        full_text="پہلے اصول",
        model_name="base",
        transcription_seconds=0.4,
    )
    monkeypatch.setattr(
        "kaatlo_pipeline.transcribe.transcribe_audio",
        lambda *args, **kwargs: fake_transcript,
    )

    _engine, session_factory = create_session_factory(test_env["settings"])
    assert (
        run_processing_pipeline(
            project_id=project_id,
            session_factory=session_factory,
            storage=test_env["storage"],
            settings=test_env["settings"],
            provider_override=_SingleClipProvider(),
        )
        == "Completed"
    )

    proj = client.get(f"/api/projects/{project_id}").json()
    assert proj["language_preference"] == "ar"
    assert proj["detected_language"] == "ur"
    assert proj["language_probability"] == 0.91
    assert proj["language_confidence"] == 0.91
    assert "conflicted" in (proj["transcript_warning"] or "").lower()

    clips = client.get(f"/api/projects/{project_id}/clips").json()["clips"]
    clip_detail = client.get(f"/api/projects/{project_id}/clips/{clips[0]['id']}").json()
    assert clip_detail["detected_language"] == "ur"
    assert clip_detail["language_confidence"] == 0.91


def test_translate_clip_captions_to_urdu_and_export_mp4(test_env, monkeypatch):
    client = register_verify_and_login(test_env, "translate_ur@example.com")
    project_id, _ = _upload_bytes_via_presigned(
        client,
        filename="sample_01_english_lecture.mp4",
        data=SAMPLE_EN_MP4.read_bytes(),
        title="English Video Translated Captions",
    )

    _engine, session_factory = create_session_factory(test_env["settings"])
    assert (
        run_processing_pipeline(
            project_id=project_id,
            session_factory=session_factory,
            storage=test_env["storage"],
            settings=test_env["settings"],
            provider_override=_SingleClipProvider(),
        )
        == "Completed"
    )

    clip_id = client.get(f"/api/projects/{project_id}/clips").json()["clips"][0]["id"]
    client.patch(
        f"/api/projects/{project_id}/clips/{clip_id}",
        json={
            "captions_json": [
                {"start": 0.0, "end": 2.0, "text": "Focus on fundamentals first."},
                {"start": 2.2, "end": 4.5, "text": "Practice builds real understanding."},
            ]
        },
        headers=csrf_headers(client),
    )

    class _UrduTranslatorProvider(AnalysisProvider):
        @property
        def name(self) -> str:
            return "test_translator"

        @property
        def model(self) -> str:
            return "test-model"

        def complete_json(self, system_prompt: str, user_prompt: str) -> str:
            return json.dumps(
                {
                    "cues": [
                        {"index": 0, "text": "پہلے بنیادی اصولوں پر توجہ دیں۔"},
                        {"index": 1, "text": "مشق سے حقیقی سمجھ پیدا ہوتی ہے۔"},
                    ]
                }
            )

    monkeypatch.setattr(
        "kaatlo_pipeline.providers.get_analysis_provider",
        lambda _settings: _UrduTranslatorProvider(),
    )

    resp = client.post(
        f"/api/projects/{project_id}/clips/{clip_id}/translate-captions",
        json={"target_language": "ur", "auto_export": True},
        headers=csrf_headers(client),
    )
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["export_meta"]["is_rtl"] is True
    assert payload["export_meta"]["width"] == 1080
    assert payload["export_meta"]["height"] == 1920
    assert payload["clip"]["caption_style"]["caption_language"] == "ur"
    assert payload["clip"]["captions_json"] == [
        {"start": 0.0, "end": 2.0, "text": "پہلے بنیادی اصولوں پر توجہ دیں۔"},
        {"start": 2.2, "end": 4.5, "text": "مشق سے حقیقی سمجھ پیدا ہوتی ہے۔"},
    ]

    # Spoken project detected_language must remain untouched ('en'), while clip caption is Urdu
    proj = client.get(f"/api/projects/{project_id}").json()
    assert proj["detected_language"] == "en"

    srt_dl = client.get(payload["clip"]["srt_url"])
    assert srt_dl.status_code == 200
    assert "پہلے بنیادی اصولوں پر توجہ دیں۔" in srt_dl.text
    assert srt_dl.headers.get("cache-control") == "no-store, max-age=0"

    mp4_dl = client.get(payload["clip"]["video_url"])
    assert mp4_dl.status_code == 200
    assert mp4_dl.headers.get("cache-control") == "no-store, max-age=0"
