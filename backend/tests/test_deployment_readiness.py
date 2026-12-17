"""Tests for free cloud deployment readiness: Neon URL normalization, Alembic head, and single-origin SPA serving."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from kaatlo_api.config import Settings
from kaatlo_api.main import create_app


def test_postgres_urls_normalize_to_psycopg_while_sqlite_stays_unchanged():
    s_postgres = Settings(DATABASE_URL="postgres://user:pw@ep-host.neon.tech/neondb?sslmode=require", _env_file=None)
    s_postgresql = Settings(DATABASE_URL="postgresql://user:pw@ep-host.neon.tech/neondb?sslmode=require", _env_file=None)
    s_sqlite = Settings(DATABASE_URL="sqlite:///./kaatlo_dev.db", _env_file=None)

    assert s_postgres.database_url.startswith("postgresql+psycopg://")
    assert s_postgresql.database_url.startswith("postgresql+psycopg://")
    assert s_sqlite.database_url == "sqlite:///./kaatlo_dev.db"


def test_single_origin_spa_serves_index_runtime_config_assets_and_404_api(tmp_path: Path):
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text(
        "<!doctype html><html><head><title>Kaatlo</title></head><body><div id='root'></div></body></html>",
        encoding="utf-8",
    )
    (assets_dir / "app.js").write_text("console.log('kaatlo');", encoding="utf-8")

    prod_settings = Settings(
        APP_ENV="production",
        SECRET_KEY="a" * 64,
        DATABASE_URL=f"sqlite:///{tmp_path / 'spa.db'}",
        FRONTEND_DIST_DIR=dist_dir,
        VITE_TURNSTILE_SITE_KEY="0x4TEST_SITE_KEY",
        VITE_SUPPORT_EMAIL="support@kaatlo.com",
        _env_file=None,
    )
    app = create_app(prod_settings)

    with TestClient(app) as client:
        root_r = client.get("/")
        assert root_r.status_code == 200
        assert "window.__KAATLO_CONFIG__" in root_r.text
        assert "0x4TEST_SITE_KEY" in root_r.text
        assert "support@kaatlo.com" in root_r.text

        spa_r = client.get("/dashboard/projects/123/clips")
        assert spa_r.status_code == 200
        assert "window.__KAATLO_CONFIG__" in spa_r.text

        asset_r = client.get("/assets/app.js")
        assert asset_r.status_code == 200
        assert "kaatlo" in asset_r.text

        api_missing = client.get("/api/nonexistent-endpoint")
        assert api_missing.status_code == 404
        assert api_missing.json() == {"detail": "Not Found"}

        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"


def test_alembic_upgrade_head_succeeds_cleanly(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "alembic_fresh.db"
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_ini = backend_dir / "alembic.ini"

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    from kaatlo_api.config import get_settings

    get_settings.cache_clear()
    try:
        cfg = Config(str(alembic_ini))
        cfg.set_main_option("script_location", str(backend_dir / "alembic"))
        command.upgrade(cfg, "head")
    finally:
        get_settings.cache_clear()

    conn = sqlite3.connect(db_path)
    try:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert {"users", "projects", "clips", "subscriptions", "billing_events", "usage_records"}.issubset(tables)
    finally:
        conn.close()


def test_processing_mode_inline_uses_executor_even_when_redis_url_is_set(monkeypatch):
    from kaatlo_api.services import processing

    submitted: list[str] = []
    celery_calls: list[str] = []

    monkeypatch.setattr(processing._LOCAL_EXECUTOR, "submit", lambda fn, pid: submitted.append(pid))
    monkeypatch.setattr(
        "kaatlo_api.celery_app.process_project_task.delay",
        lambda pid: celery_calls.append(pid),
    )

    inline_cfg = Settings(
        REDIS_URL="rediss://default:secret@example.upstash.io:6379",
        PROCESSING_MODE="inline",
        _env_file=None,
    )
    processing.enqueue_project_processing("proj-inline", settings=inline_cfg)
    assert submitted == ["proj-inline"]
    assert celery_calls == []

    auto_cfg = Settings(
        REDIS_URL="rediss://default:secret@example.upstash.io:6379",
        PROCESSING_MODE="auto",
        _env_file=None,
    )
    processing.enqueue_project_processing("proj-auto", settings=auto_cfg)
    assert celery_calls == ["proj-auto"]


def test_cross_origin_cookie_samesite_and_exposed_csrf_header(tmp_path: Path, monkeypatch):
    from kaatlo_api.config import get_settings
    from kaatlo_api.db import Base, create_session_factory, get_db
    from kaatlo_api.models import User
    from kaatlo_api.services.security import hash_password
    from kaatlo_api.services.rate_limit import reset_rate_limiter_for_tests

    db_path = tmp_path / "cors_csrf.db"
    settings = Settings(
        APP_ENV="production",
        SECRET_KEY="b" * 64,
        DATABASE_URL=f"sqlite:///{db_path}",
        COOKIE_SECURE=True,
        COOKIE_SAMESITE="none",
        CORS_ORIGINS="https://kaatlo-ui.vercel.app",
        TURNSTILE_SECRET_KEY="0x4_TEST_SECRET",
        _env_file=None,
    )
    monkeypatch.setattr("kaatlo_api.routers.auth.enforce_turnstile", lambda token, request, cfg: None)
    reset_rate_limiter_for_tests()

    engine, SessionLocal = create_session_factory(settings)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        db.add(
            User(
                email="crossorigin@example.com",
                full_name="Cross Origin",
                password_hash=hash_password("Password123!"),
                is_email_verified=True,
            )
        )
        db.commit()

    def _override_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app = create_app(settings)
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: settings

    origin = "https://kaatlo-ui.vercel.app"
    with TestClient(app, base_url="https://api.kaatlo.test") as client:
        login_r = client.post(
            "/api/auth/login",
            headers={"Origin": origin},
            json={
                "email": "crossorigin@example.com",
                "password": "Password123!",
                "turnstile_token": "tok",
            },
        )
        assert login_r.status_code == 200
        csrf_header = login_r.headers.get("X-CSRF-Token")
        assert csrf_header
        assert login_r.headers.get("access-control-allow-origin") == origin
        assert "x-csrf-token" in (login_r.headers.get("access-control-expose-headers") or "").lower()

        set_cookies = login_r.headers.get_list("set-cookie")
        assert any("samesite=none" in c.lower() and "secure" in c.lower() for c in set_cookies)

        me_r = client.get("/api/auth/me", headers={"Origin": origin})
        assert me_r.status_code == 200
        assert me_r.headers.get("X-CSRF-Token") == csrf_header

        logout_r = client.post(
            "/api/auth/logout",
            headers={"Origin": origin, "X-CSRF-Token": csrf_header},
        )
        assert logout_r.status_code == 200

    engine.dispose()


def test_s3_storage_backend_uses_path_addressing_for_supabase_compat(monkeypatch):
    from kaatlo_api.services.storage import S3StorageBackend

    captured: dict = {}

    def fake_boto_client(service_name: str, **kwargs):
        captured["service_name"] = service_name
        captured.update(kwargs)
        return object()

    monkeypatch.setattr("boto3.client", fake_boto_client)

    settings = Settings(
        STORAGE_BACKEND="s3",
        S3_ENDPOINT_URL="https://demo.storage.supabase.co/storage/v1/s3",
        S3_PUBLIC_ENDPOINT_URL="https://demo.storage.supabase.co/storage/v1/s3",
        S3_ACCESS_KEY="acc",
        S3_SECRET_KEY="sec",
        S3_BUCKET="kaatlo-media",
        S3_REGION="us-east-1",
        _env_file=None,
    )
    S3StorageBackend(settings)

    assert captured["service_name"] == "s3"
    assert captured["config"].signature_version == "s3v4"
    assert captured["config"].s3 == {"addressing_style": "path"}
