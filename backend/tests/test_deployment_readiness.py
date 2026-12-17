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
