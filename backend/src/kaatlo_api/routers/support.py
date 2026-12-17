"""Public rate-limited Support & Copyright Complaint forwarding via Brevo HTTP API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from kaatlo_api.config import Settings, get_settings
from kaatlo_api.schemas import MessageResponse, SupportContactRequest
from kaatlo_api.services.email_sender import send_support_contact_email
from kaatlo_api.services.rate_limit import rate_limit_dependency
from kaatlo_api.services.turnstile import enforce_turnstile

router = APIRouter(prefix="/support", tags=["support"])


@router.post(
    "/contact",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_dependency("support_contact", limit=5, window_seconds=300))],
)
async def submit_support_contact(
    payload: SupportContactRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    """
    Forward a Support Request or Copyright Complaint to SUPPORT_INBOX_EMAIL via Brevo.
    Rate-limited, protected by Turnstile when TURNSTILE_SECRET_KEY is configured, and fail-closed.
    """
    if (settings.turnstile_secret_key or "").strip():
        enforce_turnstile(payload.turnstile_token, request, settings)

    await send_support_contact_email(
        name=payload.name.strip(),
        email=str(payload.email).strip().lower(),
        message=payload.message.strip(),
        topic=payload.topic,
        settings=settings,
    )
    return MessageResponse(
        message="Thank you — your message has been sent to our support team."
    )
