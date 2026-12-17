"""FastAPI dependencies for authentication, CSRF protection, and email verification."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from kaatlo_api.db import get_db
from kaatlo_api.models import User, UserSession
from kaatlo_api.services.security import hash_token

SESSION_COOKIE_NAME = "kaatlo_session"
CSRF_COOKIE_NAME = "kaatlo_csrf"


def ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g. from SQLite) to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


@dataclass(frozen=True)
class AuthContext:
    user: User
    session: UserSession


def get_auth_context(
    db: Session = Depends(get_db),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> AuthContext:
    if not session_cookie:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    token_hash = hash_token(session_cookie)
    stmt = select(UserSession).where(UserSession.token_hash == token_hash)
    user_session = db.execute(stmt).scalar_one_or_none()

    if (
        user_session is None
        or user_session.revoked_at is not None
        or ensure_utc(user_session.expires_at) <= datetime.now(timezone.utc)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid. Please sign in again.",
        )

    user = db.get(User, user_session.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return AuthContext(user=user, session=user_session)


def get_current_user(auth: AuthContext = Depends(get_auth_context)) -> User:
    return auth.user


def verify_csrf(
    auth: AuthContext = Depends(get_auth_context),
    csrf_cookie: str | None = Cookie(default=None, alias=CSRF_COOKIE_NAME),
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> User:
    """Enforce double-submit CSRF cookie + DB-bound session CSRF token on mutations."""
    if (
        not csrf_cookie
        or not x_csrf_token
        or csrf_cookie != x_csrf_token
        or x_csrf_token != auth.session.csrf_token
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token.",
        )
    return auth.user


def require_verified_email(user: User = Depends(verify_csrf)) -> User:
    """Require verified email on mutating upload operations (Free-tier abuse protection)."""
    if not user.is_email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Verify your email address before uploading videos.",
        )
    return user
