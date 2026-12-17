#!/usr/bin/env sh
set -eu

cd /app/backend
alembic upgrade head

exec uvicorn kaatlo_api.main:app \
  --app-dir /app/backend/src \
  --host 0.0.0.0 \
  --port "${PORT:-7860}" \
  --proxy-headers \
  --forwarded-allow-ips="*"
