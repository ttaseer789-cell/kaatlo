"""Transactional email verification and password reset via Brevo HTTP API (fail-closed)."""

from __future__ import annotations

import html
import logging

import httpx
from fastapi import HTTPException, status

from kaatlo_api.config import Settings, get_settings

logger = logging.getLogger("kaatlo_api.email")

BREVO_SMTP_EMAIL_URL = "https://api.brevo.com/v3/smtp/email"


def ensure_brevo_configured(settings: Settings | None = None) -> tuple[str, str]:
    """Fail closed unless both BREVO_API_KEY and BREVO_SENDER_EMAIL are configured."""
    cfg = settings or get_settings()
    api_key = (cfg.brevo_api_key or "").strip()
    sender_email = (cfg.brevo_sender_email or "").strip()
    if not api_key or not sender_email:
        logger.error(
            "Email verification misconfiguration: BREVO_API_KEY or BREVO_SENDER_EMAIL is missing (fail closed)."
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email verification service is not configured",
        )
    return api_key, sender_email


def _render_email_html(
    *,
    heading: str,
    intro: str,
    button_label: str,
    action_url: str,
    expiry_note: str,
) -> str:
    safe_url = html.escape(action_url, quote=True)
    safe_heading = html.escape(heading)
    safe_intro = html.escape(intro)
    safe_btn = html.escape(button_label)
    safe_expiry = html.escape(expiry_note)
    return (
        "<!doctype html>"
        "<html lang=\"en\">"
        "<body style=\"margin:0;padding:24px;background:#f8fafc;"
        "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;"
        "color:#0B132B;\">"
        "<div style=\"max-width:520px;margin:0 auto;background:#ffffff;"
        "border:1px solid #e2e8f0;border-radius:12px;padding:32px;\">"
        f"<h1 style=\"margin:0 0 12px;font-size:20px;color:#0B132B;\">{safe_heading}</h1>"
        f"<p style=\"margin:0 0 24px;font-size:15px;line-height:1.5;color:#1e293b;\">{safe_intro}</p>"
        "<p style=\"margin:0 0 24px;\">"
        f"<a href=\"{safe_url}\" style=\"display:inline-block;background:#0d9488;"
        "color:#ffffff;text-decoration:none;font-weight:600;font-size:14px;"
        f"padding:12px 22px;border-radius:8px;\">{safe_btn}</a>"
        "</p>"
        f"<p style=\"margin:0 0 8px;font-size:13px;color:#475569;\">{safe_expiry}</p>"
        "<p style=\"margin:0;font-size:13px;color:#64748b;\">"
        "If you did not request this email, you can safely ignore it."
        "</p>"
        "</div>"
        "</body>"
        "</html>"
    )


async def send_brevo_email(
    *,
    to_email: str,
    subject: str,
    html_content: str,
    text_content: str,
    reply_to: dict[str, str] | None = None,
    error_detail: str = "Unable to send verification email right now. Please try again shortly.",
    settings: Settings | None = None,
) -> None:
    """Send a single transactional email via Brevo's HTTP v3 API."""
    api_key, sender_email = ensure_brevo_configured(settings)

    payload: dict[str, object] = {
        "sender": {"name": "Kaatlo", "email": sender_email},
        "to": [{"email": to_email}],
        "subject": subject,
        "htmlContent": html_content,
        "textContent": text_content,
    }
    if reply_to:
        payload["replyTo"] = reply_to

    headers = {
        "api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(BREVO_SMTP_EMAIL_URL, json=payload, headers=headers)
    except httpx.HTTPError as exc:
        logger.error("Brevo email transport failure (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=error_detail,
        ) from exc

    if resp.status_code < 200 or resp.status_code >= 300:
        logger.error(
            "Brevo email API returned HTTP %s (body=%s).",
            resp.status_code,
            (resp.text or "")[:300],
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=error_detail,
        )


async def send_verification_email(
    to_email: str,
    verify_url: str,
    settings: Settings | None = None,
) -> None:
    subject = "Verify your Kaatlo email"
    html_content = _render_email_html(
        heading="Verify your Kaatlo email",
        intro="Welcome to Kaatlo. Confirm your email address to activate your account and unlock video uploads.",
        button_label="Verify email address",
        action_url=verify_url,
        expiry_note="This verification link expires in 24 hours.",
    )
    text_content = (
        "Verify your Kaatlo email\n\n"
        "Confirm your email address by opening the link below:\n"
        f"{verify_url}\n\n"
        "This link expires in 24 hours.\n"
        "If you did not request this email, you can safely ignore it.\n"
    )
    await send_brevo_email(
        to_email=to_email,
        subject=subject,
        html_content=html_content,
        text_content=text_content,
        settings=settings,
    )


def ensure_support_email_configured(settings: Settings | None = None) -> tuple[str, str, str]:
    """Fail closed unless BREVO_API_KEY, BREVO_SENDER_EMAIL, and SUPPORT_INBOX_EMAIL are set."""
    cfg = settings or get_settings()
    api_key = (cfg.brevo_api_key or "").strip()
    sender_email = (cfg.brevo_sender_email or "").strip()
    inbox_email = (cfg.support_inbox_email or "").strip()
    missing = []
    if not api_key:
        missing.append("BREVO_API_KEY")
    if not sender_email:
        missing.append("BREVO_SENDER_EMAIL")
    if not inbox_email:
        missing.append("SUPPORT_INBOX_EMAIL")
    if missing:
        logger.error(
            "Support contact misconfiguration: missing %s (fail closed).",
            ", ".join(missing),
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Support contact service is not configured. Please try again later.",
        )
    return api_key, sender_email, inbox_email


async def send_support_contact_email(
    *,
    name: str,
    email: str,
    message: str,
    topic: str = "support",
    settings: Settings | None = None,
) -> None:
    """Forward a Support Request or Copyright Complaint to SUPPORT_INBOX_EMAIL via Brevo with replyTo."""
    _, _, inbox_email = ensure_support_email_configured(settings)

    topic_label = "Copyright Complaint" if topic == "copyright" else "Support Request"
    safe_name = html.escape(name)
    safe_email = html.escape(email)
    safe_message = html.escape(message).replace("\n", "<br />")

    subject = f"[Kaatlo {topic_label}] From {name}"
    html_content = (
        "<!doctype html>"
        "<html lang=\"en\">"
        "<body style=\"margin:0;padding:24px;background:#f8fafc;"
        "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;"
        "color:#0B132B;\">"
        "<div style=\"max-width:560px;margin:0 auto;background:#ffffff;"
        "border:1px solid #e2e8f0;border-radius:12px;padding:28px;\">"
        f"<h1 style=\"margin:0 0 12px;font-size:18px;color:#0B132B;\">Kaatlo {topic_label}</h1>"
        f"<p style=\"margin:0 0 6px;font-size:14px;\"><strong>From:</strong> {safe_name} ({safe_email})</p>"
        f"<p style=\"margin:0 0 16px;font-size:14px;\"><strong>Topic:</strong> {topic_label}</p>"
        "<div style=\"padding:14px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0;"
        f"font-size:14px;line-height:1.6;color:#1e293b;\">{safe_message}</div>"
        "</div>"
        "</body>"
        "</html>"
    )
    text_content = (
        f"Kaatlo {topic_label}\n"
        f"From: {name} <{email}>\n"
        f"Topic: {topic_label}\n\n"
        f"{message}\n"
    )
    await send_brevo_email(
        to_email=inbox_email,
        subject=subject,
        html_content=html_content,
        text_content=text_content,
        reply_to={"email": email, "name": name},
        error_detail="Unable to send your message right now. Please try again shortly.",
        settings=settings,
    )


async def send_password_reset_email(
    to_email: str,
    reset_url: str,
    settings: Settings | None = None,
) -> None:
    subject = "Reset your Kaatlo password"
    html_content = _render_email_html(
        heading="Reset your Kaatlo password",
        intro="We received a request to reset the password for your Kaatlo account.",
        button_label="Reset password",
        action_url=reset_url,
        expiry_note="This password reset link expires in 1 hour.",
    )
    text_content = (
        "Reset your Kaatlo password\n\n"
        "Open the link below to choose a new password:\n"
        f"{reset_url}\n\n"
        "This link expires in 1 hour.\n"
        "If you did not request this email, you can safely ignore it.\n"
    )
    await send_brevo_email(
        to_email=to_email,
        subject=subject,
        html_content=html_content,
        text_content=text_content,
        settings=settings,
    )


def ensure_support_email_configured(settings: Settings | None = None) -> tuple[str, str, str]:
    """Fail closed unless BREVO_API_KEY, BREVO_SENDER_EMAIL, and SUPPORT_INBOX_EMAIL are set."""
    cfg = settings or get_settings()
    api_key = (cfg.brevo_api_key or "").strip()
    sender_email = (cfg.brevo_sender_email or "").strip()
    inbox_email = (cfg.support_inbox_email or "").strip()
    missing = []
    if not api_key:
        missing.append("BREVO_API_KEY")
    if not sender_email:
        missing.append("BREVO_SENDER_EMAIL")
    if not inbox_email:
        missing.append("SUPPORT_INBOX_EMAIL")
    if missing:
        logger.error(
            "Support contact misconfiguration: missing %s (fail closed).",
            ", ".join(missing),
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Support contact service is not configured. Please try again later.",
        )
    return api_key, sender_email, inbox_email


async def send_support_contact_email(
    *,
    name: str,
    email: str,
    message: str,
    topic: str = "support",
    settings: Settings | None = None,
) -> None:
    """Forward a Support Request or Copyright Complaint to SUPPORT_INBOX_EMAIL via Brevo with replyTo."""
    _, _, inbox_email = ensure_support_email_configured(settings)

    topic_label = "Copyright Complaint" if topic == "copyright" else "Support Request"
    safe_name = html.escape(name)
    safe_email = html.escape(email)
    safe_message = html.escape(message).replace("\n", "<br />")

    subject = f"[Kaatlo {topic_label}] From {name}"
    html_content = (
        "<!doctype html>"
        "<html lang=\"en\">"
        "<body style=\"margin:0;padding:24px;background:#f8fafc;"
        "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;"
        "color:#0B132B;\">"
        "<div style=\"max-width:560px;margin:0 auto;background:#ffffff;"
        "border:1px solid #e2e8f0;border-radius:12px;padding:28px;\">"
        f"<h1 style=\"margin:0 0 12px;font-size:18px;color:#0B132B;\">Kaatlo {topic_label}</h1>"
        f"<p style=\"margin:0 0 6px;font-size:14px;\"><strong>From:</strong> {safe_name} ({safe_email})</p>"
        f"<p style=\"margin:0 0 16px;font-size:14px;\"><strong>Topic:</strong> {topic_label}</p>"
        "<div style=\"padding:14px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0;"
        f"font-size:14px;line-height:1.6;color:#1e293b;\">{safe_message}</div>"
        "</div>"
        "</body>"
        "</html>"
    )
    text_content = (
        f"Kaatlo {topic_label}\n"
        f"From: {name} <{email}>\n"
        f"Topic: {topic_label}\n\n"
        f"{message}\n"
    )
    await send_brevo_email(
        to_email=inbox_email,
        subject=subject,
        html_content=html_content,
        text_content=text_content,
        reply_to={"email": email, "name": name},
        error_detail="Unable to send your message right now. Please try again shortly.",
        settings=settings,
    )
