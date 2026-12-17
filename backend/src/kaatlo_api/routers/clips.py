"""Per-user isolated clip inspection, caption/trim editing, and real FFmpeg 9:16 MP4 export."""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from kaatlo_api.config import Settings, get_settings
from kaatlo_api.db import get_db
from kaatlo_api.deps import get_current_user, verify_csrf
from kaatlo_api.models import Clip, Project, ProjectAsset, User
from kaatlo_api.schemas import (
    ClipDetailResponse,
    ClipExportMeta,
    ClipExportResponse,
    ClipTranslateCaptionsRequest,
    ClipUpdateRequest,
    extract_framing_mode,
)
from kaatlo_api.services.media_probe import resolve_ffmpeg_binary, resolve_ffprobe_binary
from kaatlo_api.services.storage import get_storage_backend

router = APIRouter(prefix="/projects/{project_id}/clips", tags=["clips"])

MIN_EDIT_DURATION_SECONDS = 2.0
MAX_EDIT_DURATION_SECONDS = 120.0


def _get_owned_project_and_clip(
    db: Session,
    project_id: str,
    clip_id: str,
    user_id: str,
) -> tuple[Project, Clip]:
    project = db.execute(
        select(Project).where(Project.id == project_id, Project.user_id == user_id)
    ).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    clip = db.execute(
        select(Clip).where(
            Clip.id == clip_id,
            Clip.project_id == project.id,
            Clip.user_id == user_id,
        )
    ).scalar_one_or_none()
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")

    return project, clip


def _serialize_clip_detail(
    project: Project,
    clip: Clip,
    user: User,
    settings: Settings,
) -> ClipDetailResponse:
    storage = get_storage_backend(settings)
    source_url = (
        storage.generate_download_url(project.source_storage_key, ttl_seconds=900)
        if project.source_storage_key
        else None
    )
    return ClipDetailResponse(
        id=clip.id,
        project_id=clip.project_id,
        clip_index=clip.clip_index,
        title=clip.title,
        start_seconds=clip.start_seconds,
        end_seconds=clip.end_seconds,
        duration_seconds=clip.duration_seconds,
        sentence_start_idx=clip.sentence_start_idx,
        sentence_end_idx=clip.sentence_end_idx,
        value_score=clip.value_score,
        score_breakdown=clip.score_breakdown,
        selection_reason=clip.selection_reason,
        key_takeaway=clip.key_takeaway,
        context_risk=clip.context_risk,
        context_reason=clip.context_reason,
        context_suggested_fix=clip.context_suggested_fix,
        context_auto_fix_applied=clip.context_auto_fix_applied,
        transcript_excerpt=clip.transcript_excerpt,
        captions_json=clip.captions_json,
        caption_style=clip.caption_style,
        framing_mode=extract_framing_mode(clip.caption_style),
        full_video_note=clip.full_video_note,
        end_card_text=clip.end_card_text,
        video_url=storage.generate_download_url(clip.video_storage_key, ttl_seconds=900),
        srt_url=storage.generate_download_url(clip.srt_storage_key, ttl_seconds=900),
        vtt_url=storage.generate_download_url(clip.vtt_storage_key, ttl_seconds=900),
        created_at=clip.created_at,
        project_title=project.title,
        source_duration_seconds=project.duration_seconds,
        source_width=project.video_width,
        source_height=project.video_height,
        source_video_url=source_url,
        detected_language=(
            project.detected_language
            or (project.transcript_json or {}).get("language")
        ),
        language_probability=project.language_probability,
        language_confidence=project.language_probability,
        transcript_warning=project.transcript_warning,
        user_plan_tier=user.plan_tier,
    )


@router.get("/{clip_id}", response_model=ClipDetailResponse)
def get_clip_detail(
    project_id: str,
    clip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ClipDetailResponse:
    project, clip = _get_owned_project_and_clip(db, project_id, clip_id, user.id)
    return _serialize_clip_detail(project, clip, user, settings)


@router.patch("/{clip_id}", response_model=ClipDetailResponse)
def update_clip(
    project_id: str,
    clip_id: str,
    payload: ClipUpdateRequest,
    user: User = Depends(verify_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ClipDetailResponse:
    project, clip = _get_owned_project_and_clip(db, project_id, clip_id, user.id)

    new_start = payload.start_seconds if payload.start_seconds is not None else clip.start_seconds
    new_end = payload.end_seconds if payload.end_seconds is not None else clip.end_seconds

    if new_end <= new_start:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Clip end timestamp must be strictly greater than start timestamp.",
        )

    duration = round(new_end - new_start, 3)
    if duration < MIN_EDIT_DURATION_SECONDS or duration > MAX_EDIT_DURATION_SECONDS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Clip duration must be between {MIN_EDIT_DURATION_SECONDS:.0f}s and {MAX_EDIT_DURATION_SECONDS:.0f}s.",
        )

    if project.duration_seconds is not None and new_end > project.duration_seconds + 0.25:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Clip end timestamp cannot exceed the source video duration.",
        )

    clip.start_seconds = round(new_start, 3)
    clip.end_seconds = round(new_end, 3)
    clip.duration_seconds = duration

    if payload.title is not None:
        cleaned = payload.title.strip()
        if not cleaned:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Clip title cannot be blank.",
            )
        clip.title = cleaned

    if payload.captions_json is not None:
        sanitized_cues: list[dict[str, float | str]] = []
        for c in payload.captions_json:
            cleaned_text = c.text.strip()
            if not cleaned_text:
                continue
            c_start = max(0.0, round(c.start, 3))
            c_end = max(round(c_start + 0.1, 3), round(c.end, 3))
            sanitized_cues.append(
                {"start": c_start, "end": c_end, "text": cleaned_text}
            )
        clip.captions_json = sanitized_cues
        if clip.captions_json:
            clip.transcript_excerpt = " ".join(c["text"] for c in clip.captions_json)

    if payload.caption_style is not None:
        clip.caption_style = dict(payload.caption_style)

    if payload.framing_mode is not None:
        updated_style = dict(clip.caption_style or {})
        updated_style["framing_mode"] = payload.framing_mode
        clip.caption_style = updated_style

    if payload.key_takeaway is not None:
        clip.key_takeaway = payload.key_takeaway.strip() or None

    if payload.full_video_note is not None:
        clip.full_video_note = payload.full_video_note.strip() or clip.full_video_note

    if payload.end_card_text is not None:
        clip.end_card_text = payload.end_card_text.strip() or None

    db.commit()
    db.refresh(clip)
    return _serialize_clip_detail(project, clip, user, settings)


def _render_and_store_clip_export(
    db: Session,
    project: Project,
    clip: Clip,
    user: User,
    settings: Settings,
    language_override: str | None = None,
) -> ClipExportMeta:
    """Re-render a 9:16 MP4 + SRT/VTT from clip's captions, style, and trim range and persist bytes."""
    from kaatlo_pipeline.captions import CaptionCue
    from kaatlo_pipeline.media import FFmpegBinaries
    from kaatlo_pipeline.models import CaptionStyle
    from kaatlo_pipeline.render import render_clip_with_custom_cues

    storage = get_storage_backend(settings)

    style_dict = dict(clip.caption_style or {})
    if clip.end_card_text is not None:
        style_dict["end_card_text"] = clip.end_card_text
    elif "end_card_text" not in style_dict:
        style_dict["end_card_text"] = None

    caption_style = CaptionStyle.model_validate(style_dict)
    cues = [
        CaptionCue(
            start=float(c.get("start", 0.0)),
            end=float(c.get("end", 0.5)),
            text=str(c.get("text", "")),
        )
        for c in (clip.captions_json or [])
        if str(c.get("text", "")).strip()
    ]

    bins = FFmpegBinaries(
        ffmpeg=resolve_ffmpeg_binary(settings),
        ffprobe=resolve_ffprobe_binary(settings),
    )
    watermark = user.plan_tier == "free"
    lang_code = (
        language_override
        or style_dict.get("caption_language")
        or project.detected_language
        or (project.transcript_json or {}).get("language")
        or "en"
    )

    with tempfile.TemporaryDirectory(prefix="kaatlo_export_") as tmp_dir_str:
        out_dir = Path(tmp_dir_str)
        with storage.local_file_for_probe(project.source_storage_key) as source_path:
            artifact = render_clip_with_custom_cues(
                source_video=source_path,
                clip_id=f"clip-{clip.clip_index:02d}",
                source_mode="ai_ranked",
                start_seconds=clip.start_seconds,
                end_seconds=clip.end_seconds,
                cues=cues,
                language_code=lang_code,
                output_dir=out_dir,
                style=caption_style,
                watermark=watermark,
                binaries=bins,
            )

        mp4_bytes = storage.put_file(clip.video_storage_key, Path(artifact.mp4_path), "video/mp4")
        srt_bytes = storage.put_file(
            clip.srt_storage_key, Path(artifact.srt_path), "application/x-subrip"
        )
        vtt_bytes = storage.put_file(clip.vtt_storage_key, Path(artifact.vtt_path), "text/vtt")

    # Sync ProjectAsset byte counts
    size_map = {
        clip.video_storage_key: mp4_bytes,
        clip.srt_storage_key: srt_bytes,
        clip.vtt_storage_key: vtt_bytes,
    }
    assets = db.execute(
        select(ProjectAsset).where(
            ProjectAsset.project_id == project.id,
            ProjectAsset.storage_key.in_(list(size_map.keys())),
        )
    ).scalars()
    for asset in assets:
        asset.size_bytes = size_map[asset.storage_key]

    db.commit()
    db.refresh(clip)

    return ClipExportMeta(
        width=artifact.verified_media.width,
        height=artifact.verified_media.height,
        duration_seconds=artifact.verified_media.duration_seconds,
        contrast_ratio=artifact.contrast_ratio,
        contrast_warning=artifact.contrast_warning,
        is_rtl=artifact.is_rtl,
        font_used=artifact.font_used,
        crop_strategy=artifact.crop_strategy,
        watermarked=watermark,
    )


@router.post("/{clip_id}/export", response_model=ClipExportResponse)
def export_edited_clip(
    project_id: str,
    clip_id: str,
    user: User = Depends(verify_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ClipExportResponse:
    """Re-render a real 9:16 MP4 + SRT/VTT from the clip's edited captions, style, and trim range."""
    project, clip = _get_owned_project_and_clip(db, project_id, clip_id, user.id)
    export_meta = _render_and_store_clip_export(db, project, clip, user, settings)
    detail = _serialize_clip_detail(project, clip, user, settings)
    return ClipExportResponse(clip=detail, export_meta=export_meta)


@router.post("/{clip_id}/translate-captions", response_model=ClipExportResponse)
def translate_clip_captions(
    project_id: str,
    clip_id: str,
    payload: ClipTranslateCaptionsRequest,
    user: User = Depends(verify_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ClipExportResponse:
    """Translate timed clip captions into a target language while preserving cue timing and burning into MP4."""
    from kaatlo_pipeline.captions import CaptionCue
    from kaatlo_pipeline.config import PipelineSettings
    from kaatlo_pipeline.providers import (
        AIAnalysisNotConfiguredError,
        AIAnalysisValidationError,
        get_analysis_provider,
    )
    from kaatlo_pipeline.providers.base import AIProviderBusyError
    from kaatlo_pipeline.translate import translate_caption_cues

    project, clip = _get_owned_project_and_clip(db, project_id, clip_id, user.id)
    raw_cues = [
        CaptionCue(
            start=float(c.get("start", 0.0)),
            end=float(c.get("end", 0.5)),
            text=str(c.get("text", "")).strip(),
        )
        for c in (clip.captions_json or [])
        if str(c.get("text", "")).strip()
    ]
    if not raw_cues:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Clip has no non-empty captions to translate.",
        )

    p_settings = PipelineSettings()
    try:
        provider = get_analysis_provider(p_settings)
        source_lang = (
            (clip.caption_style or {}).get("caption_language")
            or project.detected_language
            or (project.transcript_json or {}).get("language")
            or "en"
        )
        translated_cues = translate_caption_cues(
            cues=raw_cues,
            source_language=source_lang,
            target_language=payload.target_language,
            provider=provider,
            max_retries=p_settings.analysis_max_retries,
        )
    except AIAnalysisNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI translation provider is not configured on the server.",
        ) from exc
    except AIProviderBusyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service is temporarily busy. Please try again in a moment.",
        ) from exc
    except AIAnalysisValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not parse translated captions cleanly. Please try again.",
        ) from exc

    clip.captions_json = [
        {"start": round(c.start, 3), "end": round(c.end, 3), "text": c.text}
        for c in translated_cues
    ]
    clip.transcript_excerpt = " ".join(c.text for c in translated_cues)
    updated_style = dict(clip.caption_style or {})
    updated_style["caption_language"] = payload.target_language
    updated_style["rtl_override"] = payload.target_language in ("ur", "ar")
    clip.caption_style = updated_style
    db.commit()
    db.refresh(clip)

    export_meta = _render_and_store_clip_export(
        db,
        project,
        clip,
        user,
        settings,
        language_override=payload.target_language,
    )
    detail = _serialize_clip_detail(project, clip, user, settings)
    return ClipExportResponse(clip=detail, export_meta=export_meta)
