# Kaatlo Production Deployment Guide

This guide covers deploying **Kaatlo** for **$0/month (no credit card required)** using a split architecture:
- **Frontend (SPA)**: Vercel Free (`frontend/`)
- **Backend (API + inline FFmpeg/Whisper)**: Pangea Free Sandbox (**primary**, `1 GiB` RAM / `0.5 vCPU`) or Render Free Web Service (**fallback**, `512 MB` RAM / `0.1 CPU`)
- **Database**: Neon Free PostgreSQL
- **Redis (Rate Limiting)**: Upstash Free Redis
- **Object Storage**: Supabase Storage Free (S3-compatible)

> **Why not Hugging Face Docker Spaces?** Free HF accounts now gate `cpu-basic` Docker Spaces behind a paid plan. The split architecture below stays strictly **$0/month with no card**.

---

## 0. Free $0/Month Zero-Card Split Architecture

### Step 1: Database — Neon Free PostgreSQL (No Card)
1. Sign up free at https://neon.tech (no credit card).
2. Create a project (e.g. `kaatlo-prod`) and copy the **Connection string** (`postgresql://...`).
   *(Kaatlo automatically normalizes `postgres://` and `postgresql://` to `postgresql+psycopg://` on startup and during `alembic upgrade head`.)*

### Step 2: Rate-Limit Redis — Upstash Free Redis (No Card)
1. Sign up free at https://upstash.com (no credit card) and create a Redis database.
2. Copy the **TLS Redis URL** (`rediss://default:<password>@<endpoint>.upstash.io:6379`).
3. Keep `PROCESSING_MODE=inline` on the backend so `REDIS_URL` powers distributed auth rate limiting without needing a separate paid Celery worker.

### Step 3: Object Storage — Supabase Storage Free S3 (No Card)
*(Alternative: Cloudflare R2 gives 10 GB free with 0 egress fees, but requires a credit card on file.)*
1. Sign up free at https://supabase.com (no credit card) and create a project.
2. Go to **Storage** → create a **private** bucket named `kaatlo-media`.
3. Go to **Project Settings → Storage → S3 Access Keys** → create an access key pair.
4. Set these backend variables:
   - `STORAGE_BACKEND=s3`
   - `S3_ENDPOINT_URL=https://<project-ref>.storage.supabase.co/storage/v1/s3`
   - `S3_PUBLIC_ENDPOINT_URL=https://<project-ref>.storage.supabase.co/storage/v1/s3`
   - `S3_BUCKET=kaatlo-media`
   - `S3_REGION=us-east-1`
   - `S3_ACCESS_KEY=<access_key_id>`
   - `S3_SECRET_KEY=<secret_access_key>`
   *(Kaatlo configures boto3 with `addressing_style="path"` and `signature_version="s3v4"` for Supabase S3 compatibility.)*

### Step 4: Backend — Choose Pangea Free Sandbox (Recommended) or Render Free

| Platform | Free RAM / CPU | Card Required? | Sleep / Limits | FFmpeg + `faster-whisper` (`tiny` `int8`) |
| --- | --- | --- | --- | --- |
| **Pangea Free Sandbox** (Primary) | **1 GiB RAM / 0.5 vCPU** | No (requires 30+ day GitHub account) | Scales to zero after 15m idle; **5 vCPU-h/mo** (incl. builds) & **36 GiB-h/mo** RAM, 1 GiB `/data`, 5 GiB egress | Runs short demo clips (≤ 60–90s) reliably with `WHISPER_MODEL=tiny` |
| **Render Free Web Service** (Fallback) | **512 MB RAM / 0.1 CPU** | No | Spins down after 15m idle (~30–60s cold start), 750 free instance hrs/mo | Health/auth/UI work; **FFmpeg + Whisper may OOM** on >15–30s or complex videos |

1. **Pangea Free Sandbox** (`https://pangea.host`):
   - Connect your GitHub repo using the root [`Dockerfile`](./Dockerfile) (exposes `PORT=8000`).
   - Add all backend env vars below. Note your backend URL: `https://<your-service>.pangea.host`.
2. **Render Free Fallback** (`https://render.com`):
   - Import the repo as a **Blueprint** using [`render.yaml`](./render.yaml) (or Web Service → Docker, `PORT=8000`).
   - Note your backend URL: `https://<your-service>.onrender.com`.

**Backend Environment Variables:**
| Variable | Value |
| --- | --- |
| `APP_ENV` | `production` |
| `PORT` | `8000` (or platform-injected `$PORT`) |
| `COOKIE_SECURE` | `true` |
| `COOKIE_SAMESITE` | `none` *(required because Vercel frontend & backend are cross-origin)* |
| `PROCESSING_MODE` | `inline` |
| `WHISPER_MODEL` | `tiny` |
| `WHISPER_DEVICE` | `cpu` |
| `WHISPER_COMPUTE_TYPE` | `int8` |
| `SECRET_KEY` | Generate with `python -c "import secrets; print(secrets.token_hex(32))"` |
| `DATABASE_URL` | Neon `postgresql://...` URL |
| `REDIS_URL` | Upstash `rediss://...` URL |
| `FRONTEND_BASE_URL` | `https://<your-vercel-app>.vercel.app` |
| `APP_BASE_URL` | `https://<your-vercel-app>.vercel.app` |
| `PUBLIC_API_BASE_URL` | `https://<your-backend-domain>` |
| `CORS_ORIGINS` | `https://<your-vercel-app>.vercel.app` *(exact origin, no trailing slash)* |
| `STORAGE_BACKEND` | `s3` |
| `S3_ENDPOINT_URL` / `S3_PUBLIC_ENDPOINT_URL` / `S3_BUCKET` / `S3_REGION` / `S3_ACCESS_KEY` / `S3_SECRET_KEY` | From Step 3 |
| `TURNSTILE_SECRET_KEY` | Cloudflare Turnstile secret key |
| `BREVO_API_KEY` / `BREVO_SENDER_EMAIL` / `SUPPORT_INBOX_EMAIL` | Brevo key, verified sender, support inbox |
| `LLM_PROVIDER` | `openai_compatible` |
| `OPENAI_COMPAT_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai` |
| `OPENAI_COMPAT_API_KEY` | Your Gemini / LLM API key |
| `OPENAI_COMPAT_MODEL` | `gemini-2.5-flash` |
| `OPENAI_COMPAT_FALLBACK_MODELS` | `gemini-2.5-flash-lite,gemini-2.0-flash` |

### Step 5: Frontend — Vercel Free (`frontend/`)
1. Import the repo at https://vercel.com (free Hobby plan, no card).
2. Set **Root Directory** to `frontend` (uses [`frontend/vercel.json`](./frontend/vercel.json) for SPA client-side routes like `/verify-email` and `/dashboard/*`).
3. Set **Environment Variables** in Vercel:
   - `VITE_API_BASE_URL` = `https://<your-backend-domain>` *(no trailing slash)*
   - `VITE_TURNSTILE_SITE_KEY` = Your Cloudflare Turnstile site key
   - `VITE_SUPPORT_EMAIL` = `support@kaatlo.com`
4. Deploy and copy your Vercel URL (`https://<your-vercel-app>.vercel.app`), then set `CORS_ORIGINS`, `FRONTEND_BASE_URL`, and `APP_BASE_URL` on the backend to match it.

### Step 6: Cloudflare Turnstile Hostname
In Cloudflare Dashboard → **Turnstile** → your widget → **Hostnames**, add `<your-vercel-app>.vercel.app` (and remove/keep `localhost` as needed).

### Honest Free-Tier Limitations
- **Cold starts / sleep**: Both Pangea Free Sandbox and Render Free sleep after ~15 minutes of inactivity; the first request triggers a 20–60s wake-up.
- **No concurrent worker process**: `PROCESSING_MODE=inline` runs short jobs inside the web container; sleeping/restarting mid-job interrupts processing.
- **Pangea Free monthly CPU budget**: `5 vCPU-h/month` includes Docker image builds (~1–2 builds + a handful of short test clips per month).
- **Render Free 512 MB RAM**: Suitable for auth, billing, UI, and tiny metadata tests, but `faster-whisper` + `FFmpeg` + `OpenCV` can OOM on long/HD videos.
- **Supabase Free Storage**: `50 MB` max single object size (`1 GB` total storage, `5 GB/mo` egress) and auto-pauses after `7 days` of inactivity.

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
