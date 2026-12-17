---
title: Kaatlo
emoji: 🎬
colorFrom: slate
colorTo: teal
sdk: docker
app_port: 7860
---

# Kaatlo — Impact-First AI Video Clipping SaaS

**Tagline:** Long videos in, ready-to-post Shorts out.  
**Impact line:** Clips that keep the full meaning.

Kaatlo turns long-form videos into short vertical 9:16 clips ranked by **value, clarity, and completeness** — never by virality or clickbait — with transparent **context-safety checks** and accessible **multilingual captions** (including RTL support for Urdu and Arabic).

---

## Current Status: Phase 5 — Business Features (Plans, Rollover, Quotas & Impact Access)

### Phase 5: Usage Metering, Rollover & Billing Foundation
- **Plans & Regional Pricing (PKR & USD):** Free (`30 min`, watermarked), Creator (`PKR 3,317 / $12`, `300 min`), Studio (`PKR 8,016 / $29`, `1,000 min`)
- **Exact Single-Period Rollover (`backend/src/kaatlo_api/services/billing.py`):** Unused monthly minutes carry over once into the next period and expire at the end of that following period; carried-over minutes are always deducted before current-period minutes
- **Quota & Cost Awareness:** Blocks processing when remaining minutes are insufficient (`402`) and records `minutes_charged`, `from_carried_over`, `from_current_period`, `transcription_seconds`, and `llm_calls` per project
- **One-Click Cancellation & Honest Payment Provider:** Modular `PaymentProvider` interface defaulting to `"Payments are not configured yet"` (never fakes checkout), one-click cancellation, plus an explicit `[DEV TEST TOOL]` plan switcher disabled in production (`APP_ENV=production`)
- **Student / Educator / Nonprofit Path:** Database-backed manual-review applications (`pending_review`, never auto-approved)

---

### Phase 4: Clips, Editing, and Export
- **Dedicated Project Clips View (`/dashboard/projects/:projectId/clips`):**
  - 9:16 video previews, **Value Score** with expandable 6-dimension rubric breakdown, one-line selection reasons, **Context-Safety** badges (`Safe` / `Check context` / `Needs attention`) with suggested fixes, copyable `"Watch the full video"` attribution line, and **Side-by-Side Comparison** mode
- **Interactive Caption Editor & Trimmer (`/dashboard/projects/:projectId/clips/:clipId/edit`):**
  - Word/cue caption editing preserving timestamps, **RTL Urdu & Arabic** text input + direction override, preset/font-size/color/position styling, and live **WCAG 2.1 contrast warnings** (`< 4.5:1`)
  - Precise start/end timeline trimming with `-0.5s` / `-0.1s` / `+0.1s` / `+0.5s` nudging + keyboard shortcuts (`[`, `]`, `,`, `.`)
  - Editable one-line **Key Takeaway** and **End-Card Text**
  - Real FFmpeg 1080×1920 H.264/AAC MP4 re-export (`POST /api/projects/{id}/clips/{clip_id}/export`, watermarked on Free tier) plus downloadable `.srt` and `.vtt` caption files

---

### Phase 3: Background Workers, Status Lifecycle & Idempotent Retries
- **Celery + Redis (`backend/src/kaatlo_api/celery_app.py`)** with non-blocking thread-pool fallback for Redis-free Windows development
- **Full status progression:** `Uploaded → Queued → Transcribing → Analyzing → Generating Clips → Completed / Failed` with timestamped `status_history`
- **Idempotent retries:** `POST /api/projects/{id}/retry` reuses cached `transcript_json` when already transcribed and cleans up prior clips/assets before regenerating so retries never duplicate clips
- **Honest AI error handling:** When no LLM provider is configured, jobs fail cleanly with `"AI analysis is not configured"` and never fabricate scores or clips
- **Cost-awareness telemetry:** Logs `transcription_seconds`, `llm_calls`, `processing_attempts`, and `processing_minutes_billed` per project

```powershell
# Run Celery worker (requires Redis / Docker Compose)
Push-Location backend
.\.venv\Scripts\python.exe -m celery -A kaatlo_api.celery_app worker --loglevel=info
Pop-Location
```

---

### Phase 2: Backend API & Live Storage (`backend/` + `docker-compose.yml`)
- **FastAPI + SQLAlchemy 2 + Alembic** (`backend/src/kaatlo_api/`):
  - Argon2id password hashing (`argon2-cffi`), DB-backed `httpOnly` cookie sessions, double-submit + session-bound `X-CSRF-Token` protection, generic non-enumerating auth errors, and `RateLimiter` (Redis with in-memory fallback)
  - Email verification, forgot/reset password, profile & caption defaults, and real account deletion
  - Presigned multipart upload flow (`POST /api/uploads/initiate`, direct chunk `PUT`, `POST /api/uploads/{id}/complete`, `POST /api/uploads/{id}/abort`) with `S3StorageBackend` (MinIO/S3) and `LocalDiskStorageBackend` (HMAC-signed local endpoints for Docker-free Windows development)
  - Real `ffprobe` validation on uploaded MP4/MOV streams (rejecting corrupt/fake files and removing them immediately)
  - Strict per-user project isolation (`404` for unauthorized IDs) and real storage file deletion on project/account delete
  - Automated test suite in `backend/tests/` covering auth, CSRF, rate limits, `ffprobe` validation, cross-user access isolation, and physical file deletion

#### Local Windows Dev Setup (without Docker)
```powershell
# 1. Create backend Python 3.12 venv & install dependencies
uv venv backend\.venv --python 3.12
backend\.venv\Scripts\python.exe -m ensurepip --upgrade
backend\.venv\Scripts\python.exe -m pip install -e pipeline -e "backend[dev]"

# 2. Run Alembic database migrations (uses SQLite dev DB by default)
Push-Location backend
.\.venv\Scripts\python.exe -m alembic upgrade head

# 3. Start backend API (http://127.0.0.1:8000)
.\.venv\Scripts\python.exe -m uvicorn kaatlo_api.main:app --host 127.0.0.1 --port 8000
Pop-Location

# 4. In a second terminal, start frontend (http://127.0.0.1:5173, proxies /api to :8000)
npm --prefix frontend run dev

# 5. Run backend automated tests (including cross-user isolation & real file deletion)
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

#### Full Stack via Docker Compose (Postgres + Redis + MinIO + API + Frontend)
```powershell
docker compose up --build
```

---

### Phase 1: Frontend Web Application (`frontend/`)
- React 19, TypeScript, Vite, Tailwind CSS v4, Lucide icons, React Router, TanStack Query
- Brand identity (`KaatloLogo`), accessible design system (`Button`, `Card`, `Badge`, `Input`, `Alert`, `Dialog`, `Skeleton`, `ToastProvider`)
- Public landing page with interactive **Value Score & Context-Safety** preview (clearly marked Demo Data), RTL Urdu/English caption & WCAG contrast preview, and PKR/USD pricing with Student/Educator/Nonprofit manual-review application modal
- Auth screens (`/login`, `/signup`, `/forgot-password`, `/reset-password`, `/verify-email`)
- Responsive Creator Dashboard shell (`/dashboard`, `/dashboard/projects`, `/dashboard/new`, `/dashboard/billing`, `/dashboard/settings`, `/dashboard/help`) with Empty / Demo Preview / Loading state inspector
- Draft legal pages (`/terms`, `/privacy`) clearly marked for legal review before launch

```powershell
# Install and run frontend development server
npm --prefix frontend install
npm --prefix frontend run dev

# Type-check & production build
npm --prefix frontend run build
```

---

### Phase 0: Pipeline Spike (CLI & Core Library)

Phase 0 implements the standalone `kaatlo_pipeline` package and `kaatlo-cli` tool before building the web UI or backend services:

- Real media inspection & validation via `ffprobe` (never trusts file extensions alone)
- Audio extraction (`16 kHz` mono WAV) via `ffmpeg` (auto-resolved from `FFMPEG_PATH`, system `PATH`, or `static-ffmpeg`)
- Multilingual word-level transcription & language confidence warnings via `faster-whisper`
- Complete sentence/thought-boundary segmentation across Latin, Urdu/Arabic (`۔`, `؟`), and Devanagari (`।`) scripts
- Pluggable AI analysis provider interface:
  - **Anthropic Claude API** (default)
  - **OpenAI-compatible / Ollama** local endpoint (optional)
  - Strict Pydantic schema validation with repair retries, deterministic weighted **Value Score**, and **Context-Safety** auto-fix / warnings
  - Honest `"AI analysis is not configured"` handling — never fabricates rankings or safety flags
- Speaker-aware 9:16 vertical crop planning (OpenCV face detection with smoothed median centering and center fallback)
- Real 1080×1920 H.264/AAC MP4 rendering with burned-in accessible ASS captions, WCAG 2.1 contrast warnings, RTL shaping, optional end-card attribution, plus `.srt` and `.vtt` downloads

---

## Phase 0 Quickstart

### 1. Create Python 3.12 virtual environment and install dependencies

```powershell
uv venv pipeline\.venv --python 3.12
uv pip install --python pipeline\.venv\Scripts\python.exe -e "pipeline[dev]"
```

### 2. Configure environment (optional for AI ranking)

Copy `.env.example` to `.env` and set either:
- `LLM_PROVIDER=anthropic` + `ANTHROPIC_API_KEY=...`, **or**
- `LLM_PROVIDER=openai_compatible` + `OPENAI_COMPAT_BASE_URL=http://localhost:11434/v1` + `OPENAI_COMPAT_MODEL=llama3.1:8b`

If left unconfigured, Kaatlo honestly reports **"AI analysis is not configured"** with setup instructions and will not fabricate scores.

### 3. Run unit tests

```powershell
pipeline\.venv\Scripts\pytest.exe pipeline\tests -v
```

### 4. Run the CLI on a video

```powershell
# Full run (with configured LLM provider):
pipeline\.venv\Scripts\kaatlo-cli.exe process path\to\video.mp4 --output pipeline_output\demo

# Without an LLM key yet (verifies transcription, sentence boundaries, honest unconfigured message, and renders first sentence-aligned clip for 9:16 caption verification):
pipeline\.venv\Scripts\kaatlo-cli.exe process path\to\video.mp4 --output pipeline_output\demo --export-first-sentence-clip
```

---

## External Keys & Services Checklist (Full Application Roadmap)

| Service | Required In | Environment Variable(s) | Notes |
| --- | --- | --- | --- |
| AI Analysis LLM | Phase 0+ | `LLM_PROVIDER`, `ANTHROPIC_API_KEY` or `OPENAI_COMPAT_BASE_URL` | Anthropic Claude default; Ollama/OpenAI-compat optional |
| Media Binaries | Phase 0+ | `FFMPEG_PATH`, `FFPROBE_PATH` (optional) | Falls back to `PATH` or bundled `static-ffmpeg` |
| PostgreSQL | Phase 2+ | `DATABASE_URL` | Managed via `docker-compose.yml` in Phase 2 |
| Redis | Phase 2+ | `REDIS_URL` | Celery broker & auth/upload rate limiting |
| S3 / MinIO Storage | Phase 2+ | `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET` | Private buckets + presigned URLs |
| Brevo Transactional Email | Phase 2+ | `BREVO_API_KEY`, `BREVO_SENDER_EMAIL`, `APP_BASE_URL` | Free tier: 300 emails/day; fails closed (`503`) if unconfigured |
| Payment Provider | Phase 5 | `PAYMENT_PROVIDER` | Modular interface; defaults to honest `unconfigured` state |
| Production Security | Phase 6 | `APP_ENV`, `SECRET_KEY`, `COOKIE_SECURE`, `CORS_ORIGINS` | Fails startup in `production` if `SECRET_KEY` is still a placeholder |

---

## Brevo Email Verification Setup (Free Tier — 300 emails/day)

Kaatlo sends real single-use email verification and password reset links using **Brevo's HTTP API** (`https://api.brevo.com/v3/smtp/email`) with zero dev bypasses:

1. Create a free account at Brevo (free tier includes **300 emails/day**).
2. In **Brevo → Senders, Domains & IPs**, add and verify your sender email address (or verify a sending domain with DKIM/SPF for production).
3. In **Brevo → SMTP & API → API Keys**, generate a new **API v3 Key**.
4. Add these variables to your root `.env` file:
   ```env
   BREVO_API_KEY=xkeysib-...
   BREVO_SENDER_EMAIL=verified-sender@yourdomain.com
   APP_BASE_URL=http://localhost:5173
   ```
5. Registration, resend verification, and password reset fail closed with HTTP `503` (`"Email verification service is not configured"`) whenever `BREVO_API_KEY` or `BREVO_SENDER_EMAIL` is unset.

---

## Clean-Install Verification (Local Windows / Linux Dev)

Verify everything from an empty database and storage folder before shipping changes:

```powershell
# 1. Remove any local SQLite dev database and stored files
Remove-Item -Force backend\kaatlo_dev.db* -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force backend\local_storage -ErrorAction SilentlyContinue

# 2. Apply migrations from scratch
Push-Location backend; .\.venv\Scripts\python.exe -m alembic upgrade head; Pop-Location

# 3. Run pipeline tests, backend unit + E2E tests, and frontend production build
pipeline\.venv\Scripts\python.exe -m pytest pipeline\tests -v
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
npm --prefix frontend run build
```

For production deployment (PostgreSQL, Redis/Celery worker scaling, private S3 bucket CORS, TLS/security headers, Noto RTL fonts, and legal review checklist), see [DEPLOYMENT.md](DEPLOYMENT.md).
