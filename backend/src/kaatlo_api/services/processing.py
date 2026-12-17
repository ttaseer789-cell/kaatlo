"""Background AI video processing pipeline bridging kaatlo_pipeline with DB & object storage."""

from __future__ import annotations

import logging
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from kaatlo_api.config import Settings, get_settings
from kaatlo_api.db import SessionLocal
from kaatlo_api.models import Clip, Project, ProjectAsset, UsageRecord, User, utcnow
from kaatlo_api.services.billing import (
    InsufficientMinutesError,
    consume_minutes,
    ensure_sufficient_minutes,
)
from kaatlo_api.services.media_probe import resolve_ffmpeg_binary, resolve_ffprobe_binary
from kaatlo_api.services.storage import StorageBackend, get_storage_backend

logger = logging.getLogger("kaatlo_api.processing")

# Thread pool for Docker-free Windows development when REDIS_URL is not configured.
_LOCAL_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="kaatlo-worker")


def append_status(project: Project, new_status: str) -> None:
    """Update project status and append timestamped transition to status_history."""
    project.status = new_status
    history = list(project.status_history or [])
    history.append({"status": new_status, "at": utcnow().isoformat()})
    project.status_history = history


def _build_pipeline_settings(cfg: Settings):
    from kaatlo_pipeline.config import PipelineSettings

    p_cfg = PipelineSettings()
    try:
        p_cfg.ffmpeg_path = Path(resolve_ffmpeg_binary(cfg))
        p_cfg.ffprobe_path = Path(resolve_ffprobe_binary(cfg))
    except Exception:
        pass
    return p_cfg


def _cleanup_existing_clips(db: Session, storage: StorageBackend, project_id: str) -> None:
    """Idempotency guard: remove previous clips and generated assets before re-generating."""
    existing_clips = list(
        db.execute(select(Clip).where(Clip.project_id == project_id)).scalars().all()
    )
    keys_to_delete: list[str] = []
    for clip in existing_clips:
        keys_to_delete.extend(
            [clip.video_storage_key, clip.srt_storage_key, clip.vtt_storage_key]
        )
        db.delete(clip)

    existing_assets = list(
        db.execute(
            select(ProjectAsset).where(
                ProjectAsset.project_id == project_id,
                ProjectAsset.asset_type != "source_video",
            )
        ).scalars().all()
    )
    for asset in existing_assets:
        keys_to_delete.append(asset.storage_key)
        db.delete(asset)

    if keys_to_delete:
        storage.delete_objects(keys_to_delete)
    db.flush()


def run_processing_pipeline(
    project_id: str,
    session_factory: sessionmaker[Session] | None = None,
    storage: StorageBackend | None = None,
    settings: Settings | None = None,
    provider_override: Any | None = None,
    fail_at_stage: str | None = None,
) -> str:
    """
    Execute Kaatlo's AI processing stages for a project:
    Transcribing -> Analyzing -> Generating Clips -> Completed (or Failed).
    """
    from kaatlo_pipeline.analysis import analyze_transcript
    from kaatlo_pipeline.captions import build_caption_cues
    from kaatlo_pipeline.media import FFmpegBinaries, extract_audio
    from kaatlo_pipeline.models import CaptionStyle, TranscriptResult
    from kaatlo_pipeline.providers import (
        AIAnalysisNotConfiguredError,
        AIAnalysisValidationError,
        get_analysis_provider,
    )
    from kaatlo_pipeline.providers.base import AIProviderBusyError
    from kaatlo_pipeline.render import render_clip_mp4
    from kaatlo_pipeline.transcribe import transcribe_audio

    cfg = settings or get_settings()
    factory = session_factory or SessionLocal
    store = storage or get_storage_backend(cfg)
    p_settings = _build_pipeline_settings(cfg)
    bins = FFmpegBinaries(
        ffmpeg=str(p_settings.ffmpeg_path or resolve_ffmpeg_binary(cfg)),
        ffprobe=str(p_settings.ffprobe_path or resolve_ffprobe_binary(cfg)),
    )

    db = factory()
    try:
        project = db.get(Project, project_id)
        if project is None:
            logger.warning("Project %s not found; skipping processing.", project_id)
            return "Missing"

        user = db.get(User, project.user_id)
        if user is None:
            return "Missing"

        needed_mins = max(0.1, round((project.duration_seconds or 60.0) / 60.0, 2))
        if not project.minutes_deducted:
            try:
                ensure_sufficient_minutes(db, user, needed_mins)
            except InsufficientMinutesError as exc:
                append_status(project, "Failed")
                project.error_message = str(exc)
                db.commit()
                return "Failed"

        project.processing_attempts += 1
        project.error_message = None
        db.commit()

        with tempfile.TemporaryDirectory(prefix="kaatlo_job_") as tmp_dir_str:
            work_dir = Path(tmp_dir_str)

            # -----------------------------------------------------------------
            # Stage 1: Transcribing (skipped cleanly if already cached on retry)
            # -----------------------------------------------------------------
            if project.transcript_json:
                transcript = TranscriptResult.model_validate(project.transcript_json)
                if not project.detected_language:
                    project.detected_language = transcript.language
                if project.language_probability is None:
                    project.language_probability = transcript.language_probability
                if not project.transcript_warning and transcript.low_confidence_warning:
                    project.transcript_warning = transcript.low_confidence_warning
                db.commit()
            else:
                append_status(project, "Transcribing")
                db.commit()

                if fail_at_stage == "Transcribing":
                    raise RuntimeError("Transcription failed at stage boundary.")

                wav_path = work_dir / "audio_16k.wav"
                with store.local_file_for_probe(project.source_storage_key) as source_path:
                    extract_audio(source_path, wav_path, binaries=bins)

                transcript = transcribe_audio(
                    wav_path,
                    language=project.language_preference,
                    settings=p_settings,
                )
                project.detected_language = transcript.language
                project.language_probability = transcript.language_probability
                project.transcript_warning = transcript.low_confidence_warning
                project.transcription_seconds = transcript.transcription_seconds
                project.transcript_json = transcript.model_dump(mode="json")
                db.commit()

            # -----------------------------------------------------------------
            # Stage 2: Analyzing (Value Score + Context-Safety)
            # -----------------------------------------------------------------
            append_status(project, "Analyzing")
            db.commit()

            if fail_at_stage == "Analyzing":
                raise RuntimeError("Simulated failure during AI analysis stage.")

            provider = provider_override or get_analysis_provider(p_settings)
            analysis = analyze_transcript(
                transcript=transcript,
                provider=provider,
                settings=p_settings,
            )
            project.ai_provider_used = analysis.provider
            project.ai_model_used = analysis.model
            project.llm_calls = (project.llm_calls or 0) + analysis.llm_calls
            db.commit()

            # -----------------------------------------------------------------
            # Stage 3: Generating Clips (idempotent cleanup before rendering)
            # -----------------------------------------------------------------
            append_status(project, "Generating Clips")
            _cleanup_existing_clips(db, store, project.id)
            db.commit()

            if fail_at_stage == "Generating Clips":
                raise RuntimeError("Simulated failure during clip rendering stage.")

            user_style_dict = dict(user.default_caption_style or {})
            base_style = CaptionStyle(
                preset=user_style_dict.get("preset", "high_contrast_box"),
                primary_color=user_style_dict.get("primary_color", "#FFFFFF"),
                background_color=user_style_dict.get("background_color", "#0F172A"),
                position=user_style_dict.get("position", "bottom"),
            )
            watermark = user.plan_tier == "free"

            with store.local_file_for_probe(project.source_storage_key) as source_path:
                for idx, candidate in enumerate(analysis.clips, start=1):
                    clip_out_dir = work_dir / f"clip_{idx:02d}"
                    end_card = f"Full video: {project.title}"[:120]
                    clip_style = base_style.model_copy(update={"end_card_text": end_card})

                    artifact = render_clip_mp4(
                        source_video=source_path,
                        clip=candidate,
                        transcript=transcript,
                        output_dir=clip_out_dir,
                        style=clip_style,
                        watermark=watermark,
                        binaries=bins,
                    )

                    base_key = f"users/{user.id}/projects/{project.id}/clips/{candidate.id}"
                    video_key = f"{base_key}.mp4"
                    srt_key = f"{base_key}.srt"
                    vtt_key = f"{base_key}.vtt"

                    mp4_bytes = store.put_file(video_key, Path(artifact.mp4_path), "video/mp4")
                    srt_bytes = store.put_file(srt_key, Path(artifact.srt_path), "application/x-subrip")
                    vtt_bytes = store.put_file(vtt_key, Path(artifact.vtt_path), "text/vtt")

                    db.add_all(
                        [
                            ProjectAsset(
                                project_id=project.id,
                                user_id=user.id,
                                asset_type="clip_video",
                                storage_key=video_key,
                                size_bytes=mp4_bytes,
                            ),
                            ProjectAsset(
                                project_id=project.id,
                                user_id=user.id,
                                asset_type="caption_srt",
                                storage_key=srt_key,
                                size_bytes=srt_bytes,
                            ),
                            ProjectAsset(
                                project_id=project.id,
                                user_id=user.id,
                                asset_type="caption_vtt",
                                storage_key=vtt_key,
                                size_bytes=vtt_bytes,
                            ),
                        ]
                    )

                    cues = build_caption_cues(
                        transcript.words,
                        clip_start=candidate.start,
                        clip_end=candidate.end,
                    )
                    safety = candidate.context_safety
                    scores = candidate.scores

                    clip_row = Clip(
                        project_id=project.id,
                        user_id=user.id,
                        clip_index=idx,
                        title=candidate.title,
                        start_seconds=candidate.start,
                        end_seconds=candidate.end,
                        duration_seconds=candidate.duration,
                        sentence_start_idx=candidate.sentence_start_idx,
                        sentence_end_idx=candidate.sentence_end_idx,
                        value_score=candidate.value_score or 0.0,
                        score_breakdown=scores.model_dump() if scores else {},
                        selection_reason=candidate.selection_reason,
                        key_takeaway=candidate.key_takeaway,
                        context_risk=safety.context_risk.value if safety else "low",
                        context_reason=(
                            safety.reason
                            if safety
                            else "Context check did not complete; verify manually."
                        ),
                        context_suggested_fix=safety.suggested_fix if safety else None,
                        context_auto_fix_applied=safety.auto_fix_applied if safety else False,
                        transcript_excerpt=candidate.transcript_excerpt,
                        captions_json=[
                            {"start": c.start, "end": c.end, "text": c.text} for c in cues
                        ],
                        caption_style=clip_style.model_dump(),
                        full_video_note=candidate.full_video_description_line,
                        end_card_text=end_card,
                        video_storage_key=video_key,
                        srt_storage_key=srt_key,
                        vtt_storage_key=vtt_key,
                    )
                    db.add(clip_row)

            # -----------------------------------------------------------------
            # Stage 4: Completed & Metering
            # -----------------------------------------------------------------
            duration_mins = max(
                0.1,
                round((project.duration_seconds or transcript.duration_seconds) / 60.0, 2),
            )
            project.processing_minutes_billed = duration_mins
            if not project.minutes_deducted:
                sub = ensure_sufficient_minutes(db, user, duration_mins)
                from_carried, from_current = consume_minutes(sub, duration_mins)
                project.minutes_deducted = True
                db.add(
                    UsageRecord(
                        user_id=user.id,
                        project_id=project.id,
                        minutes_charged=duration_mins,
                        from_carried_over=from_carried,
                        from_current_period=from_current,
                        transcription_seconds=project.transcription_seconds,
                        llm_calls=project.llm_calls,
                    )
                )

            project.error_message = None
            append_status(project, "Completed")
            db.commit()
            return "Completed"

    except AIAnalysisNotConfiguredError as exc:
        logger.warning("Project %s stopped: %s", project_id, exc)
        db.rollback()
        project = db.get(Project, project_id)
        if project is not None:
            append_status(project, "Failed")
            project.error_message = (
                "AI analysis is not configured. Set ANTHROPIC_API_KEY or "
                "OPENAI_COMPAT_BASE_URL in .env to analyze and rank clips."
            )
            db.commit()
        return "Failed"

    except AIAnalysisValidationError as exc:
        logger.error("Project %s AI validation error: %s", project_id, exc)
        db.rollback()
        project = db.get(Project, project_id)
        if project is not None:
            append_status(project, "Failed")
            project.error_message = (
                "AI analysis returned an invalid structured response after retries. "
                "Click Retry Processing to try again."
            )
            db.commit()
        raise

    except AIProviderBusyError as exc:
        logger.warning("Project %s stopped because AI provider is busy: %s", project_id, exc)
        db.rollback()
        project = db.get(Project, project_id)
        if project is not None:
            append_status(project, "Failed")
            project.error_message = (
                "The AI service is currently busy or experiencing high demand. "
                "Automatic retries and fallback models were attempted—no processing minutes were charged. "
                "Please wait a minute and click Retry Processing."
            )
            db.commit()
        return "Failed"

    except Exception as exc:
        logger.exception("Project %s processing failed", project_id)
        db.rollback()
        project = db.get(Project, project_id)
        if project is not None:
            append_status(project, "Failed")
            project.error_message = f"Processing failed: {str(exc)[:240]}"
            db.commit()
        raise

    finally:
        db.close()


def _run_local_background(project_id: str) -> None:
    try:
        run_processing_pipeline(project_id)
    except Exception:
        # Already persisted cleanly as Failed inside run_processing_pipeline
        pass


def enqueue_project_processing(project_id: str, settings: Settings | None = None) -> None:
    """Dispatch processing according to PROCESSING_MODE (auto, inline, or celery)."""
    cfg = settings or get_settings()
    mode = (cfg.processing_mode or "auto").strip().lower()
    use_celery = mode == "celery" or (mode == "auto" and bool(cfg.redis_url and cfg.redis_url.strip()))
    if use_celery:
        from kaatlo_api.celery_app import process_project_task

        process_project_task.delay(project_id)
    else:
        _LOCAL_EXECUTOR.submit(_run_local_background, project_id)
