"""Tests for Cloudflare Turnstile fail-closed verification, auth gating, and Redis rate limiting."""

from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from kaatlo_api.config import Settings, get_settings
from kaatlo_api.services.rate_limit import InMemoryRateLimiter, RedisRateLimiter


def test_turnstile_fails_closed_when_secret_key_missing(test_env, caplog):
    app = test_env["app"]
    missing_secret_settings = Settings(
        APP_ENV="test",
        DATABASE_URL=test_env["settings"].database_url,
        SECRET_KEY=test_env["settings"].secret_key,
        TURNSTILE_SECRET_KEY="",
        _env_file=None,
    )
    app.dependency_overrides[get_settings] = lambda: missing_secret_settings

    client = TestClient(app)
    with caplog.at_level(logging.ERROR, logger="kaatlo_api.turnstile"):
        reg = client.post(
            "/api/auth/register",
            json={
                "full_name": "Test User",
                "email": "failclosed@example.com",
                "password": "StrongPass123!",
                "turnstile_token": "test-valid-turnstile-token",
            },
        )
        login = client.post(
            "/api/auth/login",
            json={
                "email": "failclosed@example.com",
                "password": "StrongPass123!",
                "turnstile_token": "test-valid-turnstile-token",
            },
        )
        forgot = client.post(
            "/api/auth/forgot-password",
            json={
                "email": "failclosed@example.com",
                "turnstile_token": "test-valid-turnstile-token",
            },
        )
        reset = client.post(
            "/api/auth/reset-password",
            json={
                "token": "some-reset-token-value",
                "new_password": "NewStrongPass123!",
                "turnstile_token": "test-valid-turnstile-token",
            },
        )

    assert reg.status_code == 503
    assert login.status_code == 503
    assert forgot.status_code == 503
    assert reset.status_code == 503
    assert any("TURNSTILE_SECRET_KEY is not set" in rec.message for rec in caplog.records)


@pytest.mark.parametrize(
    "endpoint,body",
    [
        (
            "/api/auth/register",
            {
                "full_name": "Bot User",
                "email": "bot@example.com",
                "password": "StrongPass123!",
            },
        ),
        (
            "/api/auth/login",
            {"email": "bot@example.com", "password": "StrongPass123!"},
        ),
        ("/api/auth/forgot-password", {"email": "bot@example.com"}),
        (
            "/api/auth/reset-password",
            {"token": "some-reset-token-value", "new_password": "NewStrongPass123!"},
        ),
    ],
)
def test_turnstile_rejects_missing_and_invalid_tokens_with_generic_error(
    test_env, endpoint: str, body: dict
):
    client = test_env["client"]

    # Missing token
    missing = client.post(endpoint, json=body)
    assert missing.status_code == 400
    assert missing.json()["detail"] == "Verification failed. Please try again."

    # Invalid token (siteverify returns success: false)
    invalid = client.post(
        endpoint,
        json={**body, "turnstile_token": "bad-bot-token"},
    )
    assert invalid.status_code == 400
    assert invalid.json()["detail"] == "Verification failed. Please try again."


def test_turnstile_siteverify_forwards_remoteip_and_checks_success_true(test_env, monkeypatch):
    seen_payloads: list[dict] = []

    class _RecordingResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {"success": True}

    class _RecordingClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def post(self, url, data=None, **kwargs):
            seen_payloads.append({"url": url, "data": dict(data or {})})
            return _RecordingResp()

    monkeypatch.setattr("kaatlo_api.services.turnstile.httpx.Client", _RecordingClient)

    client = test_env["client"]
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Verified Human",
            "email": "human@example.com",
            "password": "StrongPass123!",
            "turnstile_token": "tok-real-check",
        },
        headers={"X-Forwarded-For": "203.0.113.45, 10.0.0.1"},
    )
    assert resp.status_code == 201
    assert "dev_verification_link" not in resp.json()
    assert len(test_env["sent_emails"]) == 1
    assert len(seen_payloads) == 1
    assert seen_payloads[0]["url"] == "https://challenges.cloudflare.com/turnstile/v0/siteverify"
    assert seen_payloads[0]["data"] == {
        "secret": "test-turnstile-secret-key",
        "response": "tok-real-check",
        "remoteip": "203.0.113.45",
    }


def test_reset_password_rate_limiting_and_redis_rate_limiter_layer(test_env, monkeypatch):
    client = test_env["client"]
    for _ in range(10):
        r = client.post(
            "/api/auth/reset-password",
            json={
                "token": "invalid-token-value-123",
                "new_password": "NewStrongPass123!",
                "turnstile_token": "test-valid-turnstile-token",
            },
        )
        assert r.status_code == 400

    limited = client.post(
        "/api/auth/reset-password",
        json={
            "token": "invalid-token-value-123",
            "new_password": "NewStrongPass123!",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert limited.status_code == 429

    # Verify RedisRateLimiter increments Redis atomically with window expiry
    counts: dict[str, int] = {}

    class _FakePipe:
        def __init__(self) -> None:
            self._key = ""

        def incr(self, key: str):
            self._key = key
            counts[key] = counts.get(key, 0) + 1

        def expire(self, key: str, seconds: int, nx: bool = True):
            return None

        def execute(self):
            return counts[self._key], True

    fake_redis = SimpleNamespace(
        Redis=SimpleNamespace(from_url=lambda *_args, **_kwargs: SimpleNamespace(pipeline=lambda: _FakePipe()))
    )
    monkeypatch.setitem(__import__("sys").modules, "redis", fake_redis)

    limiter = RedisRateLimiter("redis://localhost:6379/0", InMemoryRateLimiter())
    assert limiter.check_and_increment("rl:login:1.2.3.4", limit=2, window_seconds=300) is True
    assert limiter.check_and_increment("rl:login:1.2.3.4", limit=2, window_seconds=300) is True
    assert limiter.check_and_increment("rl:login:1.2.3.4", limit=2, window_seconds=300) is False
