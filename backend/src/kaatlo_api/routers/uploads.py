"""Presigned multipart upload initiation, FFprobe verification, and abort routes."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from kaatlo_api.config import Settings, get_settings
from kaatlo_api.db import get_db
from kaatlo_api.deps import require_verified_email, verify_csrf
from kaatlo_api.models import Project, ProjectAsset, User
from kaatlo_api.schemas import (
    MessageResponse,
    PresignedPartResponse,
    ProjectResponse,
    UploadCompleteRequest,
    UploadInitiateRequest,
    UploadInitiateResponse,
)
from kaatlo_api.services.billing import InsufficientMinutesError, ensure_sufficient_minutes
from kaatlo_api.services.media_probe import InvalidMediaError, probe_uploaded_video
from kaatlo_api.services.processing import append_status, enqueue_project_processing
from kaatlo_api.services.rate_limit import rate_limit_dependency
from kaatlo_api.services.storage import CompletedPartInput, get_storage_backend

router = APIRouter(prefix="/uploads", tags=["uploads"])

ALLOWED_EXTENSIONS = {".mp4", ".mov"}
ALLOWED_CONTENT_TYPES = {
    "video/mp4",
    "video/quicktime",
    "application/octet-stream",
}


def _plan_limits(user: User, settings: Settings) -> tuple[int, float]:
    if user.plan_tier == "free":
        return settings.free_max_file_bytes, settings.free_max_duration_seconds
    return settings.paid_max_file_bytes, settings.paid_max_duration_seconds


def _sanitize_filename(name: str) -> str:
    base = Path(name).name.strip()
    cleaned = "".join(c if c.isalnum() or c in (".", "-", "_") else "_" for c in base)
    return cleaned[:160] or "video.mp4"


@router.post(
    "/initiate",
    response_model=UploadInitiateResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("upload_init", limit=30, window_seconds=300))],
)
def initiate_upload(
    payload: UploadInitiateRequest,
    user: User = Depends(require_verified_email),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UploadInitiateResponse:
    if not payload.ownership_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must confirm that you own this video or have permission to use it.",
        )

    safe_name = _sanitize_filename(payload.filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only MP4 and MOV files are accepted. YouTube or social links are not supported.",
        )

    if payload.content_type.lower() not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid content type. Upload an MP4 or MOV video file.",
        )

    max_bytes, _ = _plan_limits(user, settings)
    if payload.file_size_bytes > max_bytes:
        max_mb = round(max_bytes / (1024 * 1024))
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the {max_mb} MB limit for your current plan.",
        )

    title = (payload.title or Path(safe_name).stem).strip()[:200] or "Untitled Video"

    project = Project(
        user_id=user.id,
        title=title,
        original_filename=safe_name,
        content_type=payload.content_type,
        file_size_bytes=payload.file_size_bytes,
        language_preference=payload.language_preference,
        ownership_confirmed=True,
        status="Uploading",
        source_storage_key="",
    )
    db.add(project)
    db.flush()

    storage_key = f"users/{user.id}/projects/{project.id}/source/{safe_name}"
    storage = get_storage_backend(settings)
    init_res = storage.initiate_multipart_upload(
        storage_key=storage_key,
        file_size_bytes=payload.file_size_bytes,
        content_type=payload.content_type,
        part_size_bytes=settings.upload_part_size_bytes,
    )

    project.source_storage_key = storage_key
    project.upload_id = init_res.upload_id
    db.commit()

    return UploadInitiateResponse(
        project_id=project.id,
        upload_id=init_res.upload_id,
        part_size_bytes=init_res.part_size_bytes,
        parts=[
            PresignedPartResponse(part_number=p.part_number, url=p.url)
            for p in init_res.parts
        ],
    )


@router.post("/{project_id}/complete", response_model=ProjectResponse)
def complete_upload(
    project_id: str,
    payload: UploadCompleteRequest,
    user: User = Depends(verify_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProjectResponse:
    project = db.execute(
        select(Project).where(Project.id == project_id, Project.user_id == user.id)
    ).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    if not project.upload_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active upload session for this project.",
        )

    storage = get_storage_backend(settings)
    max_bytes, max_duration = _plan_limits(user, settings)

    try:
        actual_size = storage.complete_multipart_upload(
            storage_key=project.source_storage_key,
            upload_id=project.upload_id,
            parts=[
                CompletedPartInput(part_number=p.part_number, etag=p.etag)
                for p in payload.parts
            ],
        )
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file parts were missing or expired. Please retry upload.",
        ) from exc

    if actual_size <= 0 or actual_size > max_bytes:
        storage.delete_objects([project.source_storage_key])
        db.delete(project)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded file size is invalid or exceeds your plan limit.",
        )

    # Validate actual video & audio content with ffprobe (never trust extension alone)
    try:
        with storage.local_file_for_probe(project.source_storage_key) as probe_path:
            meta = probe_uploaded_video(probe_path, settings=settings)
    except InvalidMediaError as exc:
        storage.delete_objects([project.source_storage_key])
        db.delete(project)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    if meta.duration_seconds > max_duration:
        storage.delete_objects([project.source_storage_key])
        db.delete(project)
        db.commit()
        max_mins = int(max_duration // 60)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Video duration ({meta.duration_seconds:.0f}s) exceeds your plan's {max_mins}-minute limit.",
        )

    project.file_size_bytes = actual_size
    project.duration_seconds = meta.duration_seconds
    project.video_width = meta.width
    project.video_height = meta.height
    append_status(project, "Uploaded")
    project.upload_id = None
    project.error_message = None

    asset = ProjectAsset(
        project_id=project.id,
        user_id=user.id,
        asset_type="source_video",
        storage_key=project.source_storage_key,
        size_bytes=actual_size,
    )
    db.add(asset)

    should_enqueue = False
    if payload.auto_process:
        needed_mins = max(0.1, round(meta.duration_seconds / 60.0, 2))
        try:
            ensure_sufficient_minutes(db, user, needed_mins)
            append_status(project, "Queued")
            should_enqueue = True
        except InsufficientMinutesError as exc:
            append_status(project, "Failed")
            project.error_message = str(exc)

    db.commit()
    db.refresh(project)

    if should_enqueue:
        enqueue_project_processing(project.id, settings=settings)

    preview_url = storage.generate_download_url(project.source_storage_key, ttl_seconds=900)
    resp = ProjectResponse.model_validate(project)
    resp.preview_url = preview_url
    return resp


@router.post("/{project_id}/abort", response_model=MessageResponse)
def abort_upload(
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
    storage.abort_multipart_upload(project.source_storage_key, project.upload_id)
    db.delete(project)
    db.commit()
    return MessageResponse(message="Upload cancelled and temporary chunks removed.")
