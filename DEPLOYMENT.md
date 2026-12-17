# Kaatlo Production Deployment Guide

This guide covers deploying **Kaatlo** for **$0/month (no credit card required)** on **Hugging Face Spaces (Docker, 16 GB RAM)** + **Neon Free PostgreSQL**, as well as self-hosted/AWS setups.

---

## 0. Free $0/Month Cloud Quickstart (Hugging Face Spaces + Neon Postgres)

Kaatlo runs `faster-whisper` + `FFmpeg` + `OpenCV`, which uses ~1.5–2 GB RAM while transcribing — too heavy for 512 MB free tiers (like Render Free), but fits easily inside Hugging Face Spaces' **Free CPU Basic** tier (**16 GB RAM, 2 vCPU, 50 GB ephemeral disk, free HTTPS**). The bundled [`Dockerfile`](./Dockerfile) builds the React/Vite SPA and serves both the UI and FastAPI `/api/*` on the same origin (`https://<your-user>-<space-name>.hf.space`, port `7860`).

### Step 1: Create a Free PostgreSQL Database (Neon)
1. Sign up free at https://neon.tech (no credit card).
2. Create a project (e.g. `kaatlo-prod`) and copy the **Connection string** (`postgresql://...`).
   *(Kaatlo automatically normalizes `postgres://` and `postgresql://` to `postgresql+psycopg://` on startup and during `alembic upgrade head`.)*

### Step 2: Create a Free Hugging Face Docker Space
1. Sign in at https://huggingface.co/spaces and click **New Space**.
2. Choose:
   - **Space name**: e.g. `kaatlo` (gives `https://<hf-username>-kaatlo.hf.space`)
   - **SDK**: **Docker** → **Blank**
   - **Hardware**: **CPU basic · 2 vCPU · 16 GB · FREE**
   - **Visibility**: **Public** (or **Private** if only for you — both are $0/month)
3. Note your Space URL: `https://<hf-username>-<space-name>.hf.space`

### Step 3: Add Space Secrets & Variables (`Settings → Variables and secrets`)
Never push `.env` files to git! Set these inside your Hugging Face Space **Settings**:

**Repository Secrets** (sensitive):
| Secret Name | Value |
| --- | --- |
| `SECRET_KEY` | Generate with `python -c "import secrets; print(secrets.token_hex(32))"` |
| `DATABASE_URL` | Your Neon `postgresql://...` connection string |
| `TURNSTILE_SECRET_KEY` | Your Cloudflare Turnstile secret key |
| `BREVO_API_KEY` | Your Brevo HTTP API key |
| `OPENAI_COMPAT_API_KEY` | Your Gemini / LLM API key |

**Repository Variables** (non-secret):
| Variable Name | Value |
| --- | --- |
| `APP_ENV` | `production` |
| `COOKIE_SECURE` | `true` |
| `FRONTEND_BASE_URL` | `https://<hf-username>-<space-name>.hf.space` |
| `APP_BASE_URL` | `https://<hf-username>-<space-name>.hf.space` |
| `CORS_ORIGINS` | `https://<hf-username>-<space-name>.hf.space` |
| `VITE_TURNSTILE_SITE_KEY` | Your Cloudflare Turnstile site key *(injected at runtime — no rebuild needed)* |
| `VITE_SUPPORT_EMAIL` | `support@kaatlo.com` |
| `BREVO_SENDER_EMAIL` | Your verified Brevo sender email |
| `SUPPORT_INBOX_EMAIL` | Your real inbox receiving Contact Support / Copyright messages |
| `LLM_PROVIDER` | `openai_compatible` |
| `OPENAI_COMPAT_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai` |
| `OPENAI_COMPAT_MODEL` | `gemini-3.1-flash-lite` |
| `OPENAI_COMPAT_FALLBACK_MODELS` | `gemini-3-flash-preview,gemini-flash-lite-latest` |

### Step 4: Allow Your Space Domain in Cloudflare Turnstile
In the Cloudflare Dashboard → **Turnstile** → select your widget → **Hostnames** → add `<hf-username>-<space-name>.hf.space`.

### Step 5: Push Code to Your Space (HF Access Token)
In Hugging Face → **Settings → Access Tokens**, create a token with **Write** permission, then push from the project root:

```powershell
git init
git add .
git status   # Confirm NO .env, *.db, local_storage/, or secrets appear!
git commit -m "Deploy Kaatlo to Hugging Face Spaces"
git remote add space https://<hf-username>:<HF_WRITE_TOKEN>@huggingface.co/spaces/<hf-username>/<space-name>
git push -u space main
```

When you create a Space on Hugging Face, make sure the Space's `README.md` top YAML header includes:
```yaml
---
title: Kaatlo
emoji: 🎬
colorFrom: slate
colorTo: teal
sdk: docker
app_port: 7860
---
```
*(If cloning/pulling the new empty Space repo first, keep that YAML header at the top of `README.md`.)*

Wait ~3–5 minutes for the Docker build in the Space's **Logs** tab. Once status shows **Running**:
1. Open `https://<hf-username>-<space-name>.hf.space/api/health` → `{"status":"ok","service":"kaatlo-api","storage_backend":"local"}`.
2. Sign up → receive real Brevo verification email → click verify link → upload a short MP4/MOV → export 9:16 video!

---

## 1. Mandatory Security & Environment Checklist

Before setting `APP_ENV=production`, configure all secrets in your environment or secrets manager (never commit `.env` to git):

| Variable | Production Requirement |
| --- | --- |
| `APP_ENV` | `production` (disables dev plan-switch tool `/api/billing/dev/set-plan` and enables strict startup validation) |
| `SECRET_KEY` | Strong 64+ character random value (`python -c "import secrets; print(secrets.token_hex(32))"`). Startup fails if left at any placeholder value. |
| `COOKIE_SECURE` | `true` (enforces `Secure` cookies over HTTPS) |
| `CORS_ORIGINS` | Exact production origin(s), e.g. `https://app.kaatlo.example` (never `*`, because credentialed cookies are enabled) |
| `FRONTEND_BASE_URL` | Exact frontend base URL used in verification and password-reset emails (`https://app.kaatlo.example`) |
| `DATABASE_URL` | PostgreSQL connection string (`postgresql+psycopg://...`) |
| `REDIS_URL` | Redis URL (`redis://...`) for Celery task queue and distributed rate limiting |
| `STORAGE_BACKEND` | `s3` pointing to AWS S3, Cloudflare R2, or MinIO private bucket |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Real SMTP relay for verification & password reset emails |
| `LLM_PROVIDER` & API Key | `anthropic` + `ANTHROPIC_API_KEY`, or `openai_compatible` + `OPENAI_COMPAT_BASE_URL` |
| `PAYMENT_PROVIDER` | Leave `unconfigured` until a real gateway webhook/checkout integration is audited and enabled |

### Security Headers Included by Default

The FastAPI middleware sets the following response headers on every API response:
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy: camera=(), microphone=(), geolocation=()`

Terminate TLS at a reverse proxy (Caddy, Nginx, Cloudflare, or ALB) and add HSTS (`Strict-Transport-Security: max-age=31536000; includeSubDomains`) at the proxy layer.

---

## 2. Database Migrations (PostgreSQL)

Run Alembic migrations as a one-off release step before starting or rolling API/worker replicas:

```bash
cd backend
alembic upgrade head
```

Never run `Base.metadata.create_all()` in production; schema evolution is tracked under `backend/alembic/versions/` (`0001_initial_core`, `0002_processing_and_clips`, `0003_billing_and_impact_apps`).

---

## 3. Private Object Storage & Browser Upload CORS (S3 / MinIO)

Source videos and exported vertical MP4/SRT/VTT assets live in a **private** S3/MinIO bucket accessed only through short-lived presigned URLs.

1. Keep bucket public access **blocked**.
2. Set a bucket **CORS rule** allowing direct browser `PUT` part uploads from your frontend origin:
   - **AllowedOrigins**: `https://app.kaatlo.example`
   - **AllowedMethods**: `PUT`, `GET`, `HEAD`
   - **AllowedHeaders**: `*`
   - **ExposeHeaders**: `ETag`
3. Add a lifecycle policy to abort incomplete multipart uploads after `24` hours (`AbortIncompleteMultipartUpload`).
4. Set `S3_PUBLIC_ENDPOINT_URL` to the browser-reachable endpoint if internal Docker/VPC services reach storage via an internal DNS name (`S3_ENDPOINT_URL`).

---

## 4. Worker Scaling & Multilingual Caption Fonts

The background worker runs **FFmpeg**, **faster-whisper**, **OpenCV**, and optional **Edge-TTS** / AI analysis requests:

```bash
celery -A kaatlo_api.celery_app worker --loglevel=info --concurrency=2
```

- **Concurrency & RAM:** Keep worker concurrency low (`1–2` per container with >= 4 GB RAM) when using `WHISPER_MODEL=base` or `small` on CPU (`WHISPER_COMPUTE_TYPE=int8`), or attach an NVIDIA GPU (`WHISPER_DEVICE=cuda`, `WHISPER_COMPUTE_TYPE=float16`).
- **Multilingual / RTL Fonts:** Ensure Linux worker images include font packages covering Latin, Urdu/Arabic RTL (`libass` + `harfbuzz` + `fribidi`), and Devanagari:
  - `fonts-noto-core`, `fonts-noto-ui-core`, `fonts-dejavu-core` (or `fonts-noto` / `Tahoma` equivalent)
  - Rebuild font cache inside the worker image with `fc-cache -f -v`.
- **FFmpeg:** Verify `ffmpeg -version` and `ffprobe -version` report `libass` / `subtitles` filter support (`ffmpeg -filters | grep subtitles`).

---

## 5. Frontend Build & Serving

The React + Vite frontend (`frontend/`) splits vendor chunks (`react-vendor`, `ui-vendor`) and lazy-loads every route:

```bash
npm --prefix frontend ci
npm --prefix frontend run build
```

Serve `frontend/dist/` via Nginx/CDN with SPA fallback (`try_files $uri /index.html;`) and reverse-proxy `/api/*` on the same domain to the FastAPI backend so `SameSite=Lax` HttpOnly session and CSRF cookies work seamlessly without cross-site cookie blocks.

---

## 6. Health Checks & Monitoring

- **Liveness / Readiness:** `GET /api/health` returns `200 {"status": "ok"}`.
- Alert on `5xx` API responses, Celery task failures, rising storage usage, or exhausted LLM quota.
- Monitor the database table `impact_applications` for Student / Educator / Nonprofit submissions awaiting human verification (`status = 'pending_review'`).

---

## 7. Pre-Launch Legal & Compliance Sign-Off

The built-in `/terms` and `/privacy` pages are **explicitly marked as draft templates**. Before onboarding real users or charging payments:
1. Replace draft Terms of Service and Privacy Policy copy with counsel-reviewed documents covering Pakistan/international jurisdiction, user content ownership, AI processing disclosure, and data retention.
2. Connect an audited payment gateway adapter (`PAYMENT_PROVIDER`) with verified webhook signatures before enabling paid upgrades.
3. Confirm email deletion notifications and account deletion (`DELETE /api/auth/me`) meet regional data-erasure timelines.
