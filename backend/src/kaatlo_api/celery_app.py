"""Celery application and retry-capable AI video processing task."""

from __future__ import annotations

from celery import Celery

from kaatlo_api.config import get_settings
from kaatlo_api.services.processing import run_processing_pipeline

_settings = get_settings()
_broker_url = _settings.redis_url or "redis://localhost:6379/0"

celery_app = Celery(
    "kaatlo_worker",
    broker=_broker_url,
    backend=_broker_url,
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
)


@celery_app.task(bind=True, max_retries=2, name="kaatlo.process_project")
def process_project_task(self, project_id: str) -> str:
    """Run Kaatlo AI pipeline with exponential backoff retries on transient errors."""
    try:
        return run_processing_pipeline(project_id)
    except Exception as exc:
        countdown = 10 * (2**self.request.retries)
        raise self.retry(exc=exc, countdown=countdown)
