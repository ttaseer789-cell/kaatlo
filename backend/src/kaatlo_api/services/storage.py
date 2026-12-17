"""Object storage abstraction supporting S3/MinIO presigned multipart & local disk storage."""

from __future__ import annotations

import math
import shutil
import tempfile
import uuid
from abc import ABC, abstractmethod
from collections.abc import Iterable
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from kaatlo_api.config import Settings, get_settings
from kaatlo_api.services.security import build_signed_query


@dataclass(frozen=True)
class PresignedPart:
    part_number: int
    url: str


@dataclass(frozen=True)
class MultipartInitResult:
    upload_id: str
    part_size_bytes: int
    parts: list[PresignedPart]


@dataclass(frozen=True)
class CompletedPartInput:
    part_number: int
    etag: str


class StorageBackend(ABC):
    """Storage layer interface for private uploads, signed downloads, and real deletion."""

    @abstractmethod
    def initiate_multipart_upload(
        self,
        storage_key: str,
        file_size_bytes: int,
        content_type: str,
        part_size_bytes: int,
    ) -> MultipartInitResult: ...

    @abstractmethod
    def complete_multipart_upload(
        self,
        storage_key: str,
        upload_id: str,
        parts: list[CompletedPartInput],
    ) -> int:
        """Finalize upload and return verified byte size."""

    @abstractmethod
    def abort_multipart_upload(self, storage_key: str, upload_id: str | None) -> None: ...

    @abstractmethod
    def generate_download_url(self, storage_key: str, ttl_seconds: int = 900) -> str: ...

    @abstractmethod
    def delete_objects(self, storage_keys: Iterable[str]) -> None: ...

    @abstractmethod
    @contextmanager
    def local_file_for_probe(self, storage_key: str) -> Iterator[Path]: ...

    @abstractmethod
    def put_file(self, storage_key: str, local_path: Path, content_type: str) -> int:
        """Upload/store a generated local artifact privately and return its size in bytes."""


class LocalDiskStorageBackend(StorageBackend):
    """
    Local disk storage implementing the exact presigned multipart upload & download protocol
    using HMAC-signed API endpoints so no large files bypass the presigned chunk flow.
    """

    def __init__(
        self,
        root_dir: Path,
        secret_key: str,
        public_base_url: str = "",
    ) -> None:
        self._root = Path(root_dir).resolve()
        self._objects_dir = self._root / "objects"
        self._parts_dir = self._root / "multipart"
        self._objects_dir.mkdir(parents=True, exist_ok=True)
        self._parts_dir.mkdir(parents=True, exist_ok=True)
        self._secret = secret_key
        self._public_base_url = public_base_url.strip().rstrip("/")

    def _safe_object_path(self, storage_key: str) -> Path:
        target = (self._objects_dir / storage_key).resolve()
        if not str(target).startswith(str(self._objects_dir)):
            raise ValueError("Invalid storage key path.")
        return target

    def _safe_part_dir(self, upload_id: str) -> Path:
        safe_id = "".join(c for c in upload_id if c.isalnum() or c in ("-", "_"))
        return self._parts_dir / safe_id

    def initiate_multipart_upload(
        self,
        storage_key: str,
        file_size_bytes: int,
        content_type: str,
        part_size_bytes: int,
    ) -> MultipartInitResult:
        upload_id = str(uuid.uuid4())
        self._safe_part_dir(upload_id).mkdir(parents=True, exist_ok=True)
        num_parts = max(1, math.ceil(file_size_bytes / part_size_bytes))
        parts: list[PresignedPart] = []
        for idx in range(1, num_parts + 1):
            qs = build_signed_query(
                secret_key=self._secret,
                purpose="upload_part",
                storage_key=storage_key,
                ttl_seconds=3600,
                part_number=idx,
                upload_id=upload_id,
            )
            parts.append(
                PresignedPart(
                    part_number=idx,
                    url=f"{self._public_base_url}/api/storage/local-upload?{qs}",
                )
            )
        return MultipartInitResult(
            upload_id=upload_id,
            part_size_bytes=part_size_bytes,
            parts=parts,
        )

    def write_part(self, upload_id: str, part_number: int, data: bytes) -> str:
        part_dir = self._safe_part_dir(upload_id)
        if not part_dir.exists():
            raise FileNotFoundError("Upload session does not exist or was aborted.")
        part_path = part_dir / f"part_{part_number:06d}"
        part_path.write_bytes(data)
        return f"local-{upload_id}-{part_number}"

    def complete_multipart_upload(
        self,
        storage_key: str,
        upload_id: str,
        parts: list[CompletedPartInput],
    ) -> int:
        part_dir = self._safe_part_dir(upload_id)
        if not part_dir.exists():
            raise FileNotFoundError("Upload session not found.")

        dest = self._safe_object_path(storage_key)
        dest.parent.mkdir(parents=True, exist_ok=True)

        ordered = sorted(parts, key=lambda p: p.part_number)
        total_bytes = 0
        with dest.open("wb") as out_f:
            for item in ordered:
                p_path = part_dir / f"part_{item.part_number:06d}"
                if not p_path.exists():
                    raise FileNotFoundError(f"Missing uploaded part {item.part_number}")
                chunk = p_path.read_bytes()
                out_f.write(chunk)
                total_bytes += len(chunk)

        shutil.rmtree(part_dir, ignore_errors=True)
        return total_bytes

    def abort_multipart_upload(self, storage_key: str, upload_id: str | None) -> None:
        if upload_id:
            shutil.rmtree(self._safe_part_dir(upload_id), ignore_errors=True)
        obj_path = self._safe_object_path(storage_key)
        obj_path.unlink(missing_ok=True)

    def generate_download_url(self, storage_key: str, ttl_seconds: int = 900) -> str:
        qs = build_signed_query(
            secret_key=self._secret,
            purpose="download",
            storage_key=storage_key,
            ttl_seconds=ttl_seconds,
        )
        return f"{self._public_base_url}/api/storage/local-download?{qs}"

    def resolve_existing_object(self, storage_key: str) -> Path:
        path = self._safe_object_path(storage_key)
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"Object not found: {storage_key}")
        return path

    def delete_objects(self, storage_keys: Iterable[str]) -> None:
        for key in storage_keys:
            if not key:
                continue
            target = self._safe_object_path(key)
            target.unlink(missing_ok=True)
            # Clean empty parent project folder cleanly if empty
            parent = target.parent
            while parent != self._objects_dir and parent.exists():
                try:
                    parent.rmdir()
                    parent = parent.parent
                except OSError:
                    break

    @contextmanager
    def local_file_for_probe(self, storage_key: str) -> Iterator[Path]:
        yield self.resolve_existing_object(storage_key)

    def put_file(self, storage_key: str, local_path: Path, content_type: str) -> int:
        dest = self._safe_object_path(storage_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(local_path).resolve(), dest)
        return dest.stat().st_size


class S3StorageBackend(StorageBackend):
    """S3 / MinIO private bucket storage using true presigned multipart URLs."""

    def __init__(self, settings: Settings) -> None:
        import boto3
        from botocore.config import Config

        self._bucket = settings.s3_bucket
        client_kwargs = {
            "endpoint_url": settings.s3_endpoint_url,
            "aws_access_key_id": settings.s3_access_key,
            "aws_secret_access_key": settings.s3_secret_key,
            "region_name": settings.s3_region,
            "config": Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
            ),
        }
        self._client = boto3.client("s3", **client_kwargs)
        public_endpoint = settings.s3_public_endpoint_url or settings.s3_endpoint_url
        if public_endpoint == settings.s3_endpoint_url:
            self._presign_client = self._client
        else:
            self._presign_client = boto3.client(
                "s3",
                **{**client_kwargs, "endpoint_url": public_endpoint},
            )
        self._ensure_bucket()

    def _ensure_bucket(self) -> None:
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except Exception:
            try:
                self._client.create_bucket(Bucket=self._bucket)
            except Exception:
                pass

    def initiate_multipart_upload(
        self,
        storage_key: str,
        file_size_bytes: int,
        content_type: str,
        part_size_bytes: int,
    ) -> MultipartInitResult:
        resp = self._client.create_multipart_upload(
            Bucket=self._bucket,
            Key=storage_key,
            ContentType=content_type,
        )
        upload_id = resp["UploadId"]
        num_parts = max(1, math.ceil(file_size_bytes / part_size_bytes))
        parts: list[PresignedPart] = []
        for idx in range(1, num_parts + 1):
            url = self._presign_client.generate_presigned_url(
                ClientMethod="upload_part",
                Params={
                    "Bucket": self._bucket,
                    "Key": storage_key,
                    "UploadId": upload_id,
                    "PartNumber": idx,
                },
                ExpiresIn=3600,
            )
            parts.append(PresignedPart(part_number=idx, url=url))
        return MultipartInitResult(
            upload_id=upload_id,
            part_size_bytes=part_size_bytes,
            parts=parts,
        )

    def complete_multipart_upload(
        self,
        storage_key: str,
        upload_id: str,
        parts: list[CompletedPartInput],
    ) -> int:
        self._client.complete_multipart_upload(
            Bucket=self._bucket,
            Key=storage_key,
            UploadId=upload_id,
            MultipartUpload={
                "Parts": [
                    {"PartNumber": p.part_number, "ETag": p.etag}
                    for p in sorted(parts, key=lambda x: x.part_number)
                ]
            },
        )
        head = self._client.head_object(Bucket=self._bucket, Key=storage_key)
        return int(head["ContentLength"])

    def abort_multipart_upload(self, storage_key: str, upload_id: str | None) -> None:
        if upload_id:
            try:
                self._client.abort_multipart_upload(
                    Bucket=self._bucket,
                    Key=storage_key,
                    UploadId=upload_id,
                )
            except Exception:
                pass
        self.delete_objects([storage_key])

    def generate_download_url(self, storage_key: str, ttl_seconds: int = 900) -> str:
        return self._presign_client.generate_presigned_url(
            ClientMethod="get_object",
            Params={"Bucket": self._bucket, "Key": storage_key},
            ExpiresIn=ttl_seconds,
        )

    def delete_objects(self, storage_keys: Iterable[str]) -> None:
        keys = [{"Key": k} for k in storage_keys if k]
        if not keys:
            return
        self._client.delete_objects(Bucket=self._bucket, Delete={"Objects": keys})

    @contextmanager
    def local_file_for_probe(self, storage_key: str) -> Iterator[Path]:
        suffix = Path(storage_key).suffix or ".mp4"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
            self._client.download_fileobj(self._bucket, storage_key, tmp)
            tmp.flush()
            yield Path(tmp.name)

    def put_file(self, storage_key: str, local_path: Path, content_type: str) -> int:
        src = Path(local_path).resolve()
        self._client.upload_file(
            str(src),
            self._bucket,
            storage_key,
            ExtraArgs={"ContentType": content_type},
        )
        return src.stat().st_size


_storage_singleton: StorageBackend | None = None


def get_storage_backend(settings: Settings | None = None) -> StorageBackend:
    global _storage_singleton
    if _storage_singleton is not None:
        return _storage_singleton
    cfg = settings or get_settings()
    if cfg.storage_backend == "s3":
        _storage_singleton = S3StorageBackend(cfg)
    else:
        _storage_singleton = LocalDiskStorageBackend(
            cfg.local_storage_dir,
            cfg.secret_key,
            public_base_url=cfg.public_api_base_url,
        )
    return _storage_singleton


def reset_storage_backend_for_tests(backend: StorageBackend | None = None) -> None:
    global _storage_singleton
    _storage_singleton = backend
