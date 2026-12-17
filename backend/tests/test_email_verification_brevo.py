"""Tests for Brevo HTTP API transactional email verification, fail-closed gating, and login block."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from conftest import extract_token_from_email
from fastapi.testclient import TestClient
from sqlalchemy import select

from kaatlo_api.config import Settings, get_settings
from kaatlo_api.db import create_session_factory
from kaatlo_api.models import EmailToken, User


def test_register_sends_brevo_email_stores_unverified_and_exposes_no_token(test_env):
    client = test_env["client"]
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Bilal Raza",
            "email": "bilal@example.com",
            "password": "StrongPass123!",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body == {
        "message": "If this email can be registered, we have sent a verification link. Please check your inbox."
    }
    assert "token" not in str(body).lower()

    # Check DB user state & hashed token
    _engine, session_factory = create_session_factory(test_env["settings"])
    db = session_factory()
    try:
        user = db.execute(select(User).where(User.email == "bilal@example.com")).scalar_one()
        assert user.is_email_verified is False
        tok_row = db.execute(select(EmailToken).where(EmailToken.user_id == user.id)).scalar_one()
        assert tok_row.used_at is None
        assert tok_row.purpose == "verify_email"
    finally:
        db.close()

    # Assert Brevo API call payload, headers, HTML, and plain text
    assert len(test_env["sent_emails"]) == 1
    sent = test_env["sent_emails"][0]
    assert sent["url"] == "https://api.brevo.com/v3/smtp/email"
    assert sent["headers"]["api-key"] == "test-brevo-api-key"
    payload = sent["json"]
    assert payload["sender"] == {"name": "Kaatlo", "email": "noreply@kaatlo.test"}
    assert payload["to"] == [{"email": "bilal@example.com"}]
    assert payload["subject"] == "Verify your Kaatlo email"
    assert "http://localhost:5173/verify-email?token=" in payload["textContent"]
    assert "24 hours" in payload["textContent"]
    assert "ignore" in payload["textContent"].lower()
    assert "#0d9488" in payload["htmlContent"].lower()


def test_verify_valid_reuse_expired_and_already_verified_states(test_env):
    client = test_env["client"]
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Hina Khan",
            "email": "hina@example.com",
            "password": "StrongPass123!",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    raw_token = extract_token_from_email(test_env["sent_emails"][0])

    # Unverified login MUST be rejected with generic error matching wrong email/password
    unverified_login = client.post(
        "/api/auth/login",
        json={
            "email": "hina@example.com",
            "password": "StrongPass123!",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    wrong_pw_login = client.post(
        "/api/auth/login",
        json={
            "email": "unknown_person@example.com",
            "password": "WrongPassword!",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert unverified_login.status_code == 401
    assert wrong_pw_login.status_code == 401
    assert unverified_login.json()["detail"] == wrong_pw_login.json()["detail"]

    # Valid verification succeeds
    v1 = client.post("/api/auth/verify-email", json={"token": raw_token})
    assert v1.status_code == 200
    assert v1.json()["status"] == "verified"

    # Second use of same single-use token MUST fail
    v2 = client.post("/api/auth/verify-email", json={"token": raw_token})
    assert v2.status_code == 400
    assert v2.json()["detail"] == "Verification link is invalid or expired."

    # Verified login succeeds
    ok_login = client.post(
        "/api/auth/login",
        json={
            "email": "hina@example.com",
            "password": "StrongPass123!",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert ok_login.status_code == 200

    # Expired token test
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Expired User",
            "email": "expired@example.com",
            "password": "StrongPass123!",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    exp_token = extract_token_from_email(test_env["sent_emails"][1])
    _engine, session_factory = create_session_factory(test_env["settings"])
    db = session_factory()
    try:
        user = db.execute(select(User).where(User.email == "expired@example.com")).scalar_one()
        tok = db.execute(select(EmailToken).where(EmailToken.user_id == user.id)).scalar_one()
        tok.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()
    finally:
        db.close()

    exp_resp = client.post("/api/auth/verify-email", json={"token": exp_token})
    assert exp_resp.status_code == 400


def test_missing_brevo_keys_fails_closed_without_auto_verify(test_env, caplog):
    app = test_env["app"]
    missing_brevo_settings = Settings(
        APP_ENV="test",
        DATABASE_URL=test_env["settings"].database_url,
        SECRET_KEY=test_env["settings"].secret_key,
        TURNSTILE_SECRET_KEY="test-turnstile-secret-key",
        BREVO_API_KEY="",
        BREVO_SENDER_EMAIL="",
        _env_file=None,
    )
    app.dependency_overrides[get_settings] = lambda: missing_brevo_settings
    client = TestClient(app)

    with caplog.at_level(logging.ERROR, logger="kaatlo_api.email"):
        reg = client.post(
            "/api/auth/register",
            json={
                "full_name": "No Mail",
                "email": "nomail@example.com",
                "password": "StrongPass123!",
                "turnstile_token": "test-valid-turnstile-token",
            },
        )
    assert reg.status_code == 503
    assert reg.json()["detail"] == "Email verification service is not configured"
    assert any("BREVO_API_KEY" in rec.message for rec in caplog.records)

    # Confirm no auto-verified user was left in DB
    _engine, session_factory = create_session_factory(test_env["settings"])
    db = session_factory()
    try:
        assert db.execute(select(User).where(User.email == "nomail@example.com")).scalar_one_or_none() is None
    finally:
        db.close()


def test_resend_verification_turnstile_rate_limit_and_token_rotation(test_env):
    client = test_env["client"]
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Resend User",
            "email": "resend@example.com",
            "password": "StrongPass123!",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    old_token = extract_token_from_email(test_env["sent_emails"][0])

    # Resend rejects missing Turnstile token
    no_ts = client.post("/api/auth/resend-verification", json={"email": "resend@example.com"})
    assert no_ts.status_code == 400

    # Resend succeeds cleanly for real & unknown emails with generic message and rotates token
    r1 = client.post(
        "/api/auth/resend-verification",
        json={"email": "resend@example.com", "turnstile_token": "test-valid-turnstile-token"},
    )
    r_unk = client.post(
        "/api/auth/resend-verification",
        json={"email": "nobody@example.com", "turnstile_token": "test-valid-turnstile-token"},
    )
    assert r1.status_code == 200
    assert r_unk.status_code == 200
    assert r1.json() == r_unk.json()
    assert len(test_env["sent_emails"]) == 2
    new_token = extract_token_from_email(test_env["sent_emails"][1])
    assert new_token != old_token

    # Old token invalidated when new token issued
    assert client.post("/api/auth/verify-email", json={"token": old_token}).status_code == 400
    assert client.post("/api/auth/verify-email", json={"token": new_token}).status_code == 200

    # Rate limit after 5 requests (no_ts + r1 + r_unk = 3 above, 2 more allowed, 6th returns 429)
    for _ in range(2):
        ok = client.post(
            "/api/auth/resend-verification",
            json={"email": "nobody@example.com", "turnstile_token": "test-valid-turnstile-token"},
        )
        assert ok.status_code == 200
    limited = client.post(
        "/api/auth/resend-verification",
        json={"email": "nobody@example.com", "turnstile_token": "test-valid-turnstile-token"},
    )
    assert limited.status_code == 429
