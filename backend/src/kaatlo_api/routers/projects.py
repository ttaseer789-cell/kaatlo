"""Per-user isolated project listing, processing/retry triggers, clips retrieval, and deletion."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kaatlo_api.config import Settings, get_settings
from kaatlo_api.db import get_db
from kaatlo_api.deps import get_current_user, verify_csrf
from kaatlo_api.models import Clip, Project, ProjectAsset, User
from kaatlo_api.schemas import (
    ClipListResponse,
    ClipResponse,
    MessageResponse,
    ProjectListResponse,
    ProjectResponse,
    ProjectUpdateRequest,
    extract_framing_mode,
)
from kaatlo_api.services.billing import InsufficientMinutesError, ensure_sufficient_minutes
from kaatlo_api.services.processing import append_status, enqueue_project_processing
from kaatlo_api.services.storage import get_storage_backend

router = APIRouter(prefix="/projects", tags=["projects"])

ACTIVE_PROCESSING_STATUSES = {"Queued", "Transcribing", "Analyzing", "Generating Clips"}


def _serialize_project(project: Project, clips_count: int, preview_url: str | None = None) -> ProjectResponse:
    resp = ProjectResponse.model_validate(project)
    resp.clips_count = clips_count
    resp.preview_url = preview_url
    resp.language_confidence = project.language_probability
    return resp


@router.get("", response_model=ProjectListResponse)
def list_projects(
    search: str | None = Query(default=None, max_length=120),
    status_filter: str | None = Query(default=None, alias="status", max_length=32),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectListResponse:
    stmt = (
        select(Project)
        .where(Project.user_id == user.id)
        .order_by(Project.created_at.desc())
    )
    if status_filter and status_filter.lower() != "all":
        stmt = stmt.where(Project.status == status_filter)

    rows = list(db.execute(stmt).scalars().all())
    if search and search.strip():
        needle = search.strip().lower()
        rows = [
            p
            for p in rows
            if needle in p.title.lower() or needle in p.original_filename.lower()
        ]

    counts_map: dict[str, int] = {}
    if rows:
        proj_ids = [r.id for r in rows]
        count_rows = db.execute(
            select(Clip.project_id, func.count(Clip.id))
            .where(Clip.project_id.in_(proj_ids))
            .group_by(Clip.project_id)
        ).all()
        counts_map = {pid: int(cnt) for pid, cnt in count_rows}

    return ProjectListResponse(
        projects=[_serialize_project(r, counts_map.get(r.id, 0)) for r in rows]
    )


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProjectResponse:
    project = db.execute(
        select(Project).where(Project.id == project_id, Project.user_id == user.id)
    ).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    preview_url: str | None = None
    if project.status != "Uploading" and project.source_storage_key:
        storage = get_storage_backend(settings)
        preview_url = storage.generate_download_url(
            project.source_storage_key, ttl_seconds=900
        )

    clips_count = db.execute(
        select(func.count(Clip.id)).where(Clip.project_id == project.id)
    ).scalar_one()
    return _serialize_project(project, int(clips_count), preview_url=preview_url)


@router.patch("/{project_id}", response_model=ProjectResponse)
def rename_project(
    project_id: str,
    payload: ProjectUpdateRequest,
    user: User = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = db.execute(
        select(Project).where(Project.id == project_id, Project.user_id == user.id)
    ).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    cleaned = payload.title.strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Project title cannot be blank.",
        )

    project.title = cleaned
    db.commit()
    db.refresh(project)
    clips_count = db.execute(
        select(func.count(Clip.id)).where(Clip.project_id == project.id)
    ).scalar_one()
    return _serialize_project(project, int(clips_count))


@router.post("/{project_id}/process", response_model=ProjectResponse)
def start_project_processing(
    project_id: str,
    user: User = Depends(verify_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProjectResponse:
    project = db.execute(
        select(Project).where(Project.id == project_id, Project.user_id == user.id)
    ).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    if project.status == "Uploading":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Finish uploading the video before starting AI processing.",
        )
    if project.status in ACTIVE_PROCESSING_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Project is already queued or processing.",
        )

    needed_mins = max(0.1, round((project.duration_seconds or 60.0) / 60.0, 2))
    try:
        ensure_sufficient_minutes(db, user, needed_mins)
    except InsufficientMinutesError as exc:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=str(exc),
        ) from exc

    project.error_message = None
    append_status(project, "Queued")
    db.commit()
    db.refresh(project)

    enqueue_project_processing(project.id, settings=settings)
    return _serialize_project(project, len(project.clips))


@router.post("/{project_id}/retry", response_model=ProjectResponse)
def retry_project_processing(
    project_id: str,
    user: User = Depends(verify_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProjectResponse:
    project = db.execute(
        select(Project).where(Project.id == project_id, Project.user_id == user.id)
    ).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    if project.status not in ("Failed", "Uploaded"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot retry a project in '{project.status}' state.",
        )

    needed_mins = max(0.1, round((project.duration_seconds or 60.0) / 60.0, 2))
    try:
        ensure_sufficient_minutes(db, user, needed_mins)
    except InsufficientMinutesError as exc:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=str(exc),
        ) from exc

    project.error_message = None
    append_status(project, "Queued")
    db.commit()
    db.refresh(project)

    enqueue_project_processing(project.id, settings=settings)
    return _serialize_project(project, len(project.clips))


@router.get("/{project_id}/clips", response_model=ClipListResponse)
def list_project_clips(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ClipListResponse:
    project = db.execute(
        select(Project).where(Project.id == project_id, Project.user_id == user.id)
    ).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    clip_rows = list(
        db.execute(
            select(Clip)
            .where(Clip.project_id == project.id, Clip.user_id == user.id)
            .order_by(Clip.clip_index.asc())
        ).scalars().all()
    )

    storage = get_storage_backend(settings)
    out: list[ClipResponse] = []
    for c in clip_rows:
        out.append(
            ClipResponse(
                id=c.id,
                project_id=c.project_id,
                clip_index=c.clip_index,
                title=c.title,
                start_seconds=c.start_seconds,
                end_seconds=c.end_seconds,
                duration_seconds=c.duration_seconds,
                sentence_start_idx=c.sentence_start_idx,
                sentence_end_idx=c.sentence_end_idx,
                value_score=c.value_score,
                score_breakdown=c.score_breakdown,
                selection_reason=c.selection_reason,
                key_takeaway=c.key_takeaway,
                context_risk=c.context_risk,
                context_reason=c.context_reason,
                context_suggested_fix=c.context_suggested_fix,
                context_auto_fix_applied=c.context_auto_fix_applied,
                transcript_excerpt=c.transcript_excerpt,
                captions_json=c.captions_json,
                caption_style=c.caption_style,
                framing_mode=extract_framing_mode(c.caption_style),
                full_video_note=c.full_video_note,
                end_card_text=c.end_card_text,
                video_url=storage.generate_download_url(c.video_storage_key, ttl_seconds=900),
                srt_url=storage.generate_download_url(c.srt_storage_key, ttl_seconds=900),
                vtt_url=storage.generate_download_url(c.vtt_storage_key, ttl_seconds=900),
                created_at=c.created_at,
            )
        )

    return ClipListResponse(clips=out)


@router.delete("/{project_id}", response_model=MessageResponse)
def delete_project(
    project_id: str,
    user: User = Depends(verify_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    project = db.execute(
        select(Project).where(Project.id == project_id, Project.user_id == user.id)
    ).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    storage = get_storage_backend(settings)

    keys: set[str] = set()
    if project.source_storage_key:
        keys.add(project.source_storage_key)
    if project.upload_id and project.status == "Uploading":
        storage.abort_multipart_upload(project.source_storage_key, project.upload_id)

    asset_keys = db.execute(
        select(ProjectAsset.storage_key).where(
            ProjectAsset.project_id == project.id,
            ProjectAsset.user_id == user.id,
        )
    ).scalars()
    for k in asset_keys:
        keys.add(k)

    for c in project.clips:
        keys.update([c.video_storage_key, c.srt_storage_key, c.vtt_storage_key])

    storage.delete_objects(keys)

    db.delete(project)
    db.commit()
    return MessageResponse(message="Project and all associated media files deleted permanently.")
