"""Local signed-URL upload & download endpoints (mirrors S3 presigned URL flow)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse

from kaatlo_api.config import Settings, get_settings
from kaatlo_api.services.security import verify_local_storage_signature
from kaatlo_api.services.storage import LocalDiskStorageBackend, get_storage_backend

router = APIRouter(prefix="/storage", tags=["storage"])


@router.put("/local-upload")
async def local_presigned_upload_part(
    request: Request,
    response: Response,
    key: str = Query(...),
    expires: int = Query(...),
    sig: str = Query(...),
    part: int = Query(..., ge=1),
    upload_id: str = Query(...),
    settings: Settings = Depends(get_settings),
) -> dict:
    storage = get_storage_backend(settings)
    if not isinstance(storage, LocalDiskStorageBackend):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not using local storage.")

    if not verify_local_storage_signature(
        secret_key=settings.secret_key,
        signature=sig,
        purpose="upload_part",
        storage_key=key,
        expires_at_epoch=expires,
        part_number=part,
        upload_id=upload_id,
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or expired upload URL.")

    body = await request.body()
    if not body:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty upload chunk.")

    try:
        etag = storage.write_part(upload_id=upload_id, part_number=part, data=body)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    response.headers["ETag"] = f'"{etag}"'
    return {"part_number": part, "etag": etag}


@router.get("/local-download")
def local_presigned_download(
    key: str = Query(...),
    expires: int = Query(...),
    sig: str = Query(...),
    download: bool = Query(default=False),
    settings: Settings = Depends(get_settings),
):
    storage = get_storage_backend(settings)
    if not isinstance(storage, LocalDiskStorageBackend):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not using local storage.")

    if not verify_local_storage_signature(
        secret_key=settings.secret_key,
        signature=sig,
        purpose="download",
        storage_key=key,
        expires_at_epoch=expires,
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or expired download URL.")

    try:
        path = storage.resolve_existing_object(key)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.") from exc

    ext = path.suffix.lower()
    if ext == ".mov":
        media_type = "video/quicktime"
    elif ext == ".srt":
        media_type = "application/x-subrip; charset=utf-8"
    elif ext == ".vtt":
        media_type = "text/vtt; charset=utf-8"
    else:
        media_type = "video/mp4"

    no_cache_headers = {"Cache-Control": "no-store, max-age=0"}
    if download:
        return FileResponse(
            path=path,
            media_type=media_type,
            filename=path.name,
            headers=no_cache_headers,
        )
    return FileResponse(path=path, media_type=media_type, headers=no_cache_headers)
