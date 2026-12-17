"""Shared fixtures for isolated DB, local storage, and TestClient testing."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from kaatlo_api.config import Settings, get_settings
from kaatlo_api.db import Base, create_session_factory, get_db
from kaatlo_api.main import create_app
from kaatlo_api.services.rate_limit import reset_rate_limiter_for_tests
from kaatlo_api.services.storage import LocalDiskStorageBackend, reset_storage_backend_for_tests


def extract_token_from_email(sent_email: dict) -> str:
    text = sent_email["json"]["textContent"]
    match = re.search(r"https?://\S+\?token=[A-Za-z0-9_\-]+", text)
    assert match, f"Expected verification/reset URL in email text: {text}"
    return parse_qs(urlparse(match.group(0)).query)["token"][0]


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch):
    """Provision an isolated SQLite DB, LocalDiskStorageBackend, and TestClient per test."""
    db_file = tmp_path / "test_kaatlo.db"
    storage_dir = tmp_path / "storage"

    settings = Settings(
        APP_ENV="test",
        DATABASE_URL=f"sqlite:///{db_file}",
        SECRET_KEY="test-secret-key-for-automated-suite-only",
        TURNSTILE_SECRET_KEY="test-turnstile-secret-key",
        BREVO_API_KEY="test-brevo-api-key",
        BREVO_SENDER_EMAIL="noreply@kaatlo.test",
        SUPPORT_INBOX_EMAIL="inbox@kaatlo.test",
        APP_BASE_URL="http://localhost:5173",
        COOKIE_SECURE=False,
        STORAGE_BACKEND="local",
        LOCAL_STORAGE_DIR=storage_dir,
        UPLOAD_PART_SIZE_BYTES=200_000,  # 200 KB parts to exercise multi-part uploads in tests
        FREE_MAX_FILE_BYTES=50_000_000,
        FREE_MAX_DURATION_SECONDS=600.0,
        _env_file=None,
    )

    engine, session_factory = create_session_factory(settings)
    Base.metadata.create_all(bind=engine)

    storage = LocalDiskStorageBackend(storage_dir, settings.secret_key)
    reset_storage_backend_for_tests(storage)
    reset_rate_limiter_for_tests()
    sent_emails: list[dict] = []

    class _FakeBrevoResp:
        status_code = 201
        text = '{"messageId":"<mock-msg@kaatlo.test>"}'

    class _FakeBrevoAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args) -> None:
            return None

        async def post(self, url, json=None, headers=None, **kwargs):
            sent_emails.append(
                {
                    "url": url,
                    "headers": dict(headers or {}),
                    "json": dict(json or {}),
                }
            )
            return _FakeBrevoResp()

    monkeypatch.setattr(
        "kaatlo_api.services.email_sender.httpx.AsyncClient",
        _FakeBrevoAsyncClient,
    )

    # Default mock for Cloudflare Turnstile siteverify in isolated tests
    class _FakeSiteverifyResp:
        def __init__(self, success: bool) -> None:
            self._success = success

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            if self._success:
                return {"success": True}
            return {"success": False, "error-codes": ["invalid-input-response"]}

    class _FakeTurnstileHttpClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def post(self, url, data=None, **kwargs):
            tok = (data or {}).get("response", "")
            return _FakeSiteverifyResp(tok == "test-valid-turnstile-token")

    monkeypatch.setattr(
        "kaatlo_api.services.turnstile.httpx.Client",
        _FakeTurnstileHttpClient,
    )

    app = create_app(settings)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as client:
        yield {
            "client": client,
            "storage": storage,
            "storage_dir": storage_dir,
            "settings": settings,
            "app": app,
            "sent_emails": sent_emails,
        }

    engine.dispose()
    reset_storage_backend_for_tests(None)


def register_verify_and_login(
    env: dict,
    email: str,
    full_name: str = "Test User",
    password: str = "StrongPass123!",
) -> TestClient:
    """Helper returning a fresh TestClient authenticated & email-verified as `email`."""
    client = TestClient(env["app"])
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert reg.status_code == 201
    assert "dev_verification_link" not in reg.json()
    assert len(env["sent_emails"]) >= 1
    token = extract_token_from_email(env["sent_emails"][-1])

    ver = client.post("/api/auth/verify-email", json={"token": token})
    assert ver.status_code == 200

    login = client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": password,
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert login.status_code == 200
    return client


def csrf_headers(client: TestClient) -> dict[str, str]:
    csrf = client.cookies.get("kaatlo_csrf")
    assert csrf, "Expected kaatlo_csrf cookie after login"
    return {"X-CSRF-Token": csrf}
