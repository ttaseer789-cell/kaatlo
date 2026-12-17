FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libpq5 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    fonts-noto-core \
    && rm -rf /var/lib/apt/lists/*

COPY pipeline/pyproject.toml /app/pipeline/pyproject.toml
COPY pipeline/src /app/pipeline/src
COPY backend/pyproject.toml /app/backend/pyproject.toml
COPY backend/src /app/backend/src
COPY backend/alembic.ini /app/backend/alembic.ini
COPY backend/alembic /app/backend/alembic

RUN pip install --no-cache-dir /app/pipeline /app/backend

WORKDIR /app/backend
EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn kaatlo_api.main:app --host 0.0.0.0 --port 8000"]
