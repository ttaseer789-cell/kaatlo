"""Argon2id password hashing, session/email token hashing, and HMAC signed URL tokens."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from urllib.parse import urlencode

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_ph = PasswordHasher()


def hash_password(plain: str) -> str:
    return _ph.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, plain)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def sign_local_storage_params(
    secret_key: str,
    purpose: str,
    storage_key: str,
    expires_at_epoch: int,
    part_number: int | None = None,
    upload_id: str | None = None,
) -> str:
    """Create HMAC-SHA256 signature for local presigned upload/download URLs."""
    canonical = f"{purpose}:{storage_key}:{expires_at_epoch}:{part_number or ''}:{upload_id or ''}"
    return hmac.new(
        secret_key.encode("utf-8"),
        canonical.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_local_storage_signature(
    secret_key: str,
    signature: str,
    purpose: str,
    storage_key: str,
    expires_at_epoch: int,
    part_number: int | None = None,
    upload_id: str | None = None,
) -> bool:
    if int(time.time()) > expires_at_epoch:
        return False
    expected = sign_local_storage_params(
        secret_key=secret_key,
        purpose=purpose,
        storage_key=storage_key,
        expires_at_epoch=expires_at_epoch,
        part_number=part_number,
        upload_id=upload_id,
    )
    return hmac.compare_digest(expected, signature)


def build_signed_query(
    secret_key: str,
    purpose: str,
    storage_key: str,
    ttl_seconds: int = 900,
    part_number: int | None = None,
    upload_id: str | None = None,
) -> str:
    expires = int(time.time()) + ttl_seconds
    sig = sign_local_storage_params(
        secret_key=secret_key,
        purpose=purpose,
        storage_key=storage_key,
        expires_at_epoch=expires,
        part_number=part_number,
        upload_id=upload_id,
    )
    params: dict[str, str | int] = {
        "key": storage_key,
        "expires": expires,
        "sig": sig,
    }
    if part_number is not None:
        params["part"] = part_number
    if upload_id is not None:
        params["upload_id"] = upload_id
    return urlencode(params)
