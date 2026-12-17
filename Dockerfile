# Multi-stage single-origin production image for Hugging Face Spaces (Free CPU Basic, 16 GB RAM, port 7860)
# Stage 1: Build the React/Vite SPA
FROM node:20-slim AS frontend-builder

WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

# Stage 2: FastAPI + faster-whisper + FFmpeg + OpenCV + Noto multilingual/RTL fonts
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_ENV=production \
    COOKIE_SECURE=true \
    STORAGE_BACKEND=local \
    LOCAL_STORAGE_DIR=/tmp/kaatlo_storage \
    FRONTEND_DIST_DIR=/app/frontend_dist \
    HF_HOME=/tmp/hf_cache \
    WHISPER_MODEL=base \
    WHISPER_DEVICE=cpu \
    WHISPER_COMPUTE_TYPE=int8 \
    PORT=7860

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    fontconfig \
    fonts-noto-core \
    fonts-noto-extra \
    fonts-dejavu-core \
    libgl1 \
    libglib2.0-0 \
    && fc-cache -f -v \
    && rm -rf /var/lib/apt/lists/*

RUN useradd -m -u 1000 user

WORKDIR /app

COPY pipeline/ /app/pipeline/
COPY backend/ /app/backend/
COPY docker/start.sh /app/docker/start.sh
COPY --from=frontend-builder /build/frontend/dist /app/frontend_dist

RUN pip install --no-cache-dir /app/pipeline /app/backend \
    && sed -i 's/\r$//' /app/docker/start.sh \
    && chmod +x /app/docker/start.sh \
    && mkdir -p /tmp/kaatlo_storage /tmp/hf_cache \
    && chown -R user:user /app /tmp/kaatlo_storage /tmp/hf_cache

USER user
EXPOSE 7860

CMD ["/app/docker/start.sh"]
