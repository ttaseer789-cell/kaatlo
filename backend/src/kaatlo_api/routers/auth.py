"""Authentication, email verification, password reset, and account deletion routes."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from kaatlo_api.config import Settings, get_settings
from kaatlo_api.deps import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    AuthContext,
    ensure_utc,
    get_auth_context,
    get_current_user,
    verify_csrf,
)
from kaatlo_api.db import get_db
from kaatlo_api.models import EmailToken, ProjectAsset, User, UserSession
from kaatlo_api.schemas import (
    AuthResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    RegisterResponse,
    ResendVerificationRequest,
    ResetPasswordRequest,
    UpdateProfileRequest,
    UserResponse,
    VerifyEmailRequest,
    VerifyEmailResponse,
)
from kaatlo_api.services.email_sender import (
    ensure_brevo_configured,
    send_password_reset_email,
    send_verification_email,
)
from kaatlo_api.services.rate_limit import rate_limit_dependency
from kaatlo_api.services.security import (
    generate_token,
    hash_password,
    hash_token,
    verify_password,
)
from kaatlo_api.services.storage import get_storage_backend
from kaatlo_api.services.turnstile import enforce_turnstile

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookies(
    response: Response,
    raw_session_token: str,
    csrf_token: str,
    settings: Settings,
) -> None:
    max_age = settings.session_ttl_hours * 3600
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_session_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )
    # Readable by JS on same-origin; cross-origin frontends read the exposed X-CSRF-Token header
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )
    response.headers["X-CSRF-Token"] = csrf_token


def _clear_session_cookies(response: Response, settings: Settings | None = None) -> None:
    cfg = settings or get_settings()
    response.delete_cookie(
        SESSION_COOKIE_NAME,
        path="/",
        secure=cfg.cookie_secure,
        samesite=cfg.cookie_samesite,
    )
    response.delete_cookie(
        CSRF_COOKIE_NAME,
        path="/",
        secure=cfg.cookie_secure,
        samesite=cfg.cookie_samesite,
    )


def _issue_email_token(
    db: Session,
    user: User,
    purpose: str,
    ttl_hours: int,
) -> str:
    raw = secrets.token_urlsafe(32)
    record = EmailToken(
        user_id=user.id,
        token_hash=hash_token(raw),
        purpose=purpose,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=ttl_hours),
        used_at=None,
    )
    db.add(record)
    return raw


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("register", limit=15, window_seconds=300))],
)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RegisterResponse:
    enforce_turnstile(payload.turnstile_token, request, settings)
    ensure_brevo_configured(settings)

    email_norm = payload.email.strip().lower()
    existing = db.execute(select(User).where(User.email == email_norm)).scalar_one_or_none()

    generic_msg = (
        "If this email can be registered, we have sent a verification link. "
        "Please check your inbox."
    )

    if existing is not None:
        return RegisterResponse(message=generic_msg)

    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        is_email_verified=False,
        plan_tier="free",
    )
    db.add(user)
    db.flush()

    raw_token = _issue_email_token(db, user, purpose="verify_email", ttl_hours=24)
    db.flush()

    verify_url = f"{settings.effective_app_base_url}/verify-email?token={raw_token}"
    try:
        await send_verification_email(user.email, verify_url, settings=settings)
    except Exception:
        db.rollback()
        raise

    db.commit()
    return RegisterResponse(message=generic_msg)


@router.post("/verify-email", response_model=VerifyEmailResponse)
def verify_email(
    payload: VerifyEmailRequest,
    db: Session = Depends(get_db),
) -> VerifyEmailResponse:
    t_hash = hash_token(payload.token)
    token_row = db.execute(
        select(EmailToken).where(
            EmailToken.token_hash == t_hash,
            EmailToken.purpose == "verify_email",
        )
    ).scalar_one_or_none()

    now = datetime.now(timezone.utc)
    if (
        token_row is None
        or token_row.used_at is not None
        or ensure_utc(token_row.expires_at) <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification link is invalid or expired.",
        )

    user = db.get(User, token_row.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification link is invalid or expired.",
        )

    already_verified = bool(user.is_email_verified)
    token_row.used_at = now
    user.is_email_verified = True
    db.commit()

    if already_verified:
        return VerifyEmailResponse(
            message="Your email is already verified. You can sign in.",
            status="already_verified",
        )
    return VerifyEmailResponse(
        message="Email verified successfully. You can now sign in and upload videos.",
        status="verified",
    )


@router.post(
    "/resend-verification",
    response_model=RegisterResponse,
    dependencies=[Depends(rate_limit_dependency("resend_verify", limit=5, window_seconds=300))],
)
async def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RegisterResponse:
    enforce_turnstile(payload.turnstile_token, request, settings)
    ensure_brevo_configured(settings)

    email_norm = payload.email.strip().lower()
    user = db.execute(select(User).where(User.email == email_norm)).scalar_one_or_none()
    generic_msg = (
        "If an unverified account exists for that email, we have sent a verification link. "
        "Please check your inbox."
    )

    if user is not None and not user.is_email_verified:
        now = datetime.now(timezone.utc)
        old_tokens = db.execute(
            select(EmailToken).where(
                EmailToken.user_id == user.id,
                EmailToken.purpose == "verify_email",
                EmailToken.used_at.is_(None),
            )
        ).scalars()
        for old in old_tokens:
            old.used_at = now

        raw_token = _issue_email_token(db, user, purpose="verify_email", ttl_hours=24)
        db.flush()
        verify_url = f"{settings.effective_app_base_url}/verify-email?token={raw_token}"
        try:
            await send_verification_email(user.email, verify_url, settings=settings)
        except Exception:
            db.rollback()
            raise
        db.commit()

    return RegisterResponse(message=generic_msg)


@router.post(
    "/login",
    response_model=AuthResponse,
    dependencies=[Depends(rate_limit_dependency("login", limit=20, window_seconds=300))],
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    enforce_turnstile(payload.turnstile_token, request, settings)
    email_norm = payload.email.strip().lower()
    user = db.execute(select(User).where(User.email == email_norm)).scalar_one_or_none()

    # Generic error message prevents user & verification status enumeration
    if (
        user is None
        or not verify_password(payload.password, user.password_hash)
        or not user.is_email_verified
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password, or your email has not been verified yet.",
        )

    raw_session = generate_token(32)
    csrf_token = generate_token(24)
    session_row = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw_session),
        csrf_token=csrf_token,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=settings.session_ttl_hours),
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent", "")[:500] or None,
    )
    db.add(session_row)
    db.commit()

    _set_session_cookies(response, raw_session, csrf_token, settings)
    return AuthResponse(user=UserResponse.model_validate(user))


@router.post("/logout", response_model=MessageResponse)
def logout(
    response: Response,
    auth: AuthContext = Depends(get_auth_context),
    _csrf_user: User = Depends(verify_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    auth.session.revoked_at = datetime.now(timezone.utc)
    db.commit()
    _clear_session_cookies(response, settings)
    return MessageResponse(message="Signed out.")


@router.get("/me", response_model=UserResponse)
def get_me(
    response: Response,
    auth: AuthContext = Depends(get_auth_context),
) -> UserResponse:
    response.headers["X-CSRF-Token"] = auth.session.csrf_token
    return UserResponse.model_validate(auth.user)


@router.patch("/me", response_model=UserResponse)
def update_me(
    payload: UpdateProfileRequest,
    user: User = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> UserResponse:
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.default_caption_language is not None:
        user.default_caption_language = payload.default_caption_language
    if payload.default_caption_style is not None:
        user.default_caption_style = payload.default_caption_style
    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    payload: ChangePasswordRequest,
    user: User = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> MessageResponse:
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    return MessageResponse(message="Password updated successfully.")


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    dependencies=[Depends(rate_limit_dependency("forgot_pw", limit=10, window_seconds=300))],
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ForgotPasswordResponse:
    enforce_turnstile(payload.turnstile_token, request, settings)
    ensure_brevo_configured(settings)

    email_norm = payload.email.strip().lower()
    user = db.execute(select(User).where(User.email == email_norm)).scalar_one_or_none()
    generic_msg = (
        "If an account exists for that email address, password reset instructions have been sent."
    )

    if user is not None:
        raw_token = _issue_email_token(db, user, purpose="reset_password", ttl_hours=1)
        db.flush()
        reset_url = f"{settings.effective_app_base_url}/reset-password?token={raw_token}"
        try:
            await send_password_reset_email(user.email, reset_url, settings=settings)
        except Exception:
            db.rollback()
            raise
        db.commit()

    return ForgotPasswordResponse(message=generic_msg)


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_dependency("reset_pw", limit=10, window_seconds=300))],
)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    enforce_turnstile(payload.turnstile_token, request, settings)
    t_hash = hash_token(payload.token)
    token_row = db.execute(
        select(EmailToken).where(
            EmailToken.token_hash == t_hash,
            EmailToken.purpose == "reset_password",
        )
    ).scalar_one_or_none()

    now = datetime.now(timezone.utc)
    if (
        token_row is None
        or token_row.used_at is not None
        or ensure_utc(token_row.expires_at) <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset link is invalid or expired.",
        )

    user = db.get(User, token_row.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset link is invalid or expired.",
        )

    user.password_hash = hash_password(payload.new_password)
    token_row.used_at = now

    # Revoke active sessions on password reset
    sessions = db.execute(
        select(UserSession).where(
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
        )
    ).scalars()
    for sess in sessions:
        sess.revoked_at = now

    db.commit()
    return MessageResponse(message="Password has been reset. You can now sign in.")


@router.delete("/account", response_model=MessageResponse)
def delete_account(
    response: Response,
    user: User = Depends(verify_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    """Permanently delete user account, all projects, and all stored media files."""
    storage = get_storage_backend(settings)

    # Collect all storage keys owned by this user across projects & assets
    keys_to_delete: set[str] = set()
    for proj in user.projects:
        if proj.source_storage_key:
            keys_to_delete.add(proj.source_storage_key)
        if proj.upload_id and proj.status == "Uploading":
            storage.abort_multipart_upload(proj.source_storage_key, proj.upload_id)
        for c in proj.clips:
            keys_to_delete.update([c.video_storage_key, c.srt_storage_key, c.vtt_storage_key])

    asset_keys = db.execute(
        select(ProjectAsset.storage_key).where(ProjectAsset.user_id == user.id)
    ).scalars()
    for key in asset_keys:
        keys_to_delete.add(key)

    storage.delete_objects(keys_to_delete)

    db.delete(user)
    db.commit()
    _clear_session_cookies(response, settings)
    return MessageResponse(message="Your account and all uploaded files have been permanently deleted.")
