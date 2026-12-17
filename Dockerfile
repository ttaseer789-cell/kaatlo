# Production backend image for Pangea Free Sandbox (1 GiB RAM / 0.5 vCPU) or Render Free (512 MB RAM)
# Frontend SPA is deployed separately to Vercel (see DEPLOYMENT.md).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_ENV=production \
    COOKIE_SECURE=true \
    COOKIE_SAMESITE=none \
    PROCESSING_MODE=inline \
    STORAGE_BACKEND=local \
    LOCAL_STORAGE_DIR=/tmp/kaatlo_storage \
    HF_HOME=/tmp/hf_cache \
    WHISPER_MODEL=tiny \
    WHISPER_DEVICE=cpu \
    WHISPER_COMPUTE_TYPE=int8 \
    PORT=8000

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

RUN pip install --no-cache-dir /app/pipeline /app/backend \
    && sed -i 's/\r$//' /app/docker/start.sh \
    && chmod +x /app/docker/start.sh \
    && mkdir -p /tmp/kaatlo_storage /tmp/hf_cache \
    && chown -R user:user /app /tmp/kaatlo_storage /tmp/hf_cache

USER user
EXPOSE 8000

CMD ["/app/docker/start.sh"]
