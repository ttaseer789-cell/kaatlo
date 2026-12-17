"""Kaatlo FastAPI application factory."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from kaatlo_api.config import Settings, get_settings
from kaatlo_api.routers import (
    auth,
    billing,
    clips,
    health,
    local_storage,
    projects,
    support,
    uploads,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("kaatlo_api")


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()

    if cfg.app_env.lower() == "production" and cfg.secret_key in (
        "",
        "dev-only-change-this-secret-key-before-production",
        "replace-with-a-random-64-char-secret-in-production",
    ):
        raise RuntimeError(
            "SECRET_KEY must be set to a strong unique value in production."
        )

    app = FastAPI(
        title="Kaatlo API",
        version="0.2.0",
        description="Impact-first AI video clipping SaaS backend.",
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        return response

    cors_origin_regex = (
        r"^https?://(localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)(:\d+)?$"
        if cfg.app_env.lower() != "production"
        else None
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_origin_regex=cors_origin_regex,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
        expose_headers=["X-CSRF-Token"],
    )

    @app.exception_handler(Exception)
    async def safe_unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "An internal error occurred. Please try again."},
        )

    app.include_router(health.router, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    app.include_router(uploads.router, prefix="/api")
    app.include_router(projects.router, prefix="/api")
    app.include_router(clips.router, prefix="/api")
    app.include_router(billing.router, prefix="/api")
    app.include_router(support.router, prefix="/api")
    app.include_router(local_storage.router, prefix="/api")

    # Optional single-origin SPA hosting (used in Hugging Face Spaces / Docker production)
    dist_dir = cfg.frontend_dist_dir
    if dist_dir and (dist_dir / "index.html").is_file():
        dist_root = dist_dir.resolve()
        assets_dir = dist_root / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="spa-assets")

        raw_index = (dist_root / "index.html").read_text(encoding="utf-8")
        runtime_config = {
            "turnstileSiteKey": (cfg.vite_turnstile_site_key or "").strip(),
            "supportEmail": (cfg.vite_support_email or "support@kaatlo.com").strip()
            or "support@kaatlo.com",
        }
        safe_json = json.dumps(runtime_config).replace("</", "<\\/")
        config_script = f"<script>window.__KAATLO_CONFIG__={safe_json};</script>"
        if "</head>" in raw_index:
            rendered_index = raw_index.replace("</head>", f"{config_script}\n  </head>", 1)
        else:
            rendered_index = f"{config_script}{raw_index}"

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str):
            if full_path == "api" or full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not Found")
            if full_path:
                candidate = (dist_root / full_path).resolve()
                if candidate.is_file() and candidate.is_relative_to(dist_root):
                    return FileResponse(candidate)
            return HTMLResponse(rendered_index)

    return app


app = create_app()
