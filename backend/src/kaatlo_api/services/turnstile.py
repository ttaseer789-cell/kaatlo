"""Cloudflare Turnstile verification helper (strict fail-closed)."""

from __future__ import annotations

import logging

import httpx
from fastapi import HTTPException, Request, status

from kaatlo_api.config import Settings, get_settings

logger = logging.getLogger("kaatlo_api.turnstile")

TURNSTILE_SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def extract_client_ip(request: Request) -> str | None:
    """Resolve client IP from X-Forwarded-For (first hop) or direct socket address."""
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client else None


def verify_turnstile_token(
    token: str | None,
    remote_ip: str | None = None,
    *,
    settings: Settings | None = None,
) -> bool:
    """
    Verify a Cloudflare Turnstile token against Cloudflare's siteverify endpoint.
    Fails closed when TURNSTILE_SECRET_KEY is missing or siteverify rejects/errors.
    """
    cfg = settings or get_settings()
    secret = (cfg.turnstile_secret_key or "").strip()
    if not secret:
        logger.error(
            "Turnstile misconfiguration: TURNSTILE_SECRET_KEY is not set; rejecting request (fail closed)."
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Verification service is not configured. Please try again later.",
        )

    cleaned_token = (token or "").strip()
    if not cleaned_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification failed. Please try again.",
        )

    form_data: dict[str, str] = {
        "secret": secret,
        "response": cleaned_token,
    }
    if remote_ip:
        form_data["remoteip"] = remote_ip

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(TURNSTILE_SITEVERIFY_URL, data=form_data)
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        logger.warning("Turnstile siteverify request failed (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Verification failed. Please try again.",
        ) from exc

    if payload.get("success") is True:
        return True

    logger.warning(
        "Turnstile verification rejected token (error-codes=%s).",
        payload.get("error-codes", []),
    )
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Verification failed. Please try again.",
    )


def enforce_turnstile(
    token: str | None,
    request: Request,
    settings: Settings,
) -> None:
    """FastAPI route helper enforcing Turnstile using the caller's IP."""
    verify_turnstile_token(token, extract_client_ip(request), settings=settings)
