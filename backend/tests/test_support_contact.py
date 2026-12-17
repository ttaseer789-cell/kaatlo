"""Tests for POST /api/support/contact Brevo forwarding, fail-closed gating, Turnstile, and rate limits."""

from __future__ import annotations

import logging

from fastapi.testclient import TestClient

from kaatlo_api.config import Settings, get_settings


def test_support_contact_sends_via_brevo_with_reply_to(test_env):
    client = test_env["client"]
    resp = client.post(
        "/api/support/contact",
        json={
            "name": "Zainab Tariq",
            "email": "zainab@example.com",
            "topic": "copyright",
            "message": "Please review clip-01 under project Demo; it belongs to our university channel.",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert resp.status_code == 200, resp.text
    assert "sent" in resp.json()["message"].lower()

    assert len(test_env["sent_emails"]) == 1
    sent = test_env["sent_emails"][0]
    assert sent["url"] == "https://api.brevo.com/v3/smtp/email"
    payload = sent["json"]
    assert payload["sender"] == {"name": "Kaatlo", "email": "noreply@kaatlo.test"}
    assert payload["to"] == [{"email": "inbox@kaatlo.test"}]
    assert payload["replyTo"] == {"email": "zainab@example.com", "name": "Zainab Tariq"}
    assert "Copyright Complaint" in payload["subject"]
    assert "university channel" in payload["textContent"]


def test_support_contact_fails_closed_when_inbox_or_brevo_missing(test_env, caplog):
    app = test_env["app"]

    no_inbox_settings = Settings(
        APP_ENV="test",
        DATABASE_URL=test_env["settings"].database_url,
        SECRET_KEY=test_env["settings"].secret_key,
        TURNSTILE_SECRET_KEY="",
        BREVO_API_KEY="test-brevo-api-key",
        BREVO_SENDER_EMAIL="noreply@kaatlo.test",
        SUPPORT_INBOX_EMAIL="",
        _env_file=None,
    )
    app.dependency_overrides[get_settings] = lambda: no_inbox_settings
    client = TestClient(app)

    with caplog.at_level(logging.ERROR, logger="kaatlo_api.email"):
        r1 = client.post(
            "/api/support/contact",
            json={
                "name": "User One",
                "email": "one@example.com",
                "message": "Help with caption export sizing on mobile.",
            },
        )
    assert r1.status_code == 503
    assert "not configured" in r1.json()["detail"].lower()
    assert any("SUPPORT_INBOX_EMAIL" in rec.message for rec in caplog.records)

    no_brevo_settings = Settings(
        APP_ENV="test",
        DATABASE_URL=test_env["settings"].database_url,
        SECRET_KEY=test_env["settings"].secret_key,
        TURNSTILE_SECRET_KEY="",
        BREVO_API_KEY="",
        BREVO_SENDER_EMAIL="",
        SUPPORT_INBOX_EMAIL="inbox@kaatlo.test",
        _env_file=None,
    )
    app.dependency_overrides[get_settings] = lambda: no_brevo_settings
    r2 = client.post(
        "/api/support/contact",
        json={
            "name": "User Two",
            "email": "two@example.com",
            "message": "Help with caption export sizing on mobile.",
        },
    )
    assert r2.status_code == 503
    assert "not configured" in r2.json()["detail"].lower()
    assert test_env["sent_emails"] == []


def test_support_contact_turnstile_and_rate_limit(test_env):
    client = test_env["client"]

    # Missing Turnstile token rejected when TURNSTILE_SECRET_KEY is configured
    missing_ts = client.post(
        "/api/support/contact",
        json={
            "name": "User A",
            "email": "usera@example.com",
            "message": "Question about video processing limits and minutes.",
        },
    )
    assert missing_ts.status_code == 400
    assert missing_ts.json()["detail"] == "Verification failed. Please try again."

    # Rate limit is 5 requests per 300s window (1 above + 4 more = 5, 6th returns 429)
    for _ in range(4):
        ok = client.post(
            "/api/support/contact",
            json={
                "name": "User B",
                "email": "userb@example.com",
                "message": "Question about video processing limits and minutes.",
                "turnstile_token": "test-valid-turnstile-token",
            },
        )
        assert ok.status_code == 200

    limited = client.post(
        "/api/support/contact",
        json={
            "name": "User C",
            "email": "userc@example.com",
            "message": "Question about video processing limits and minutes.",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert limited.status_code == 429
