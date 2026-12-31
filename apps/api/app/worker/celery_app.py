"""Celery + Redis worker configuration with strict resource bounds (token-drain.md)."""

from __future__ import annotations

from celery import Celery

from app.settings import Settings, get_settings
from app.worker.beat_schedule import build_celery_beat_schedule

WORKER_SOFT_TIME_LIMIT_SECONDS = 30
WORKER_HARD_TIME_LIMIT_SECONDS = 60
WORKER_MAX_TASKS_PER_CHILD = 500
WORKER_MAX_MEMORY_PER_CHILD_KB = 256_000  # 256 MB cap prevents unbounded RSS leak (TOK T3)
WORKER_RESULT_EXPIRES_SECONDS = 3600
WORKER_MAX_RETRIES = 3


def create_celery_app(settings: Settings | None = None) -> Celery:
    """Create a bounded Celery application configured for Redis broker & backend."""
    cfg = settings or get_settings()
    app = Celery(
        "aarogyavahan",
        broker=cfg.celery_broker_url,
        backend=cfg.celery_result_backend,
        include=["app.worker.jobs.tasks"],
    )
    app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="Asia/Kolkata",
        enable_utc=True,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        task_ignore_result=True,
        worker_prefetch_multiplier=1,
        worker_max_tasks_per_child=WORKER_MAX_TASKS_PER_CHILD,
        worker_max_memory_per_child=WORKER_MAX_MEMORY_PER_CHILD_KB,
        task_soft_time_limit=WORKER_SOFT_TIME_LIMIT_SECONDS,
        task_time_limit=WORKER_HARD_TIME_LIMIT_SECONDS,
        result_expires=WORKER_RESULT_EXPIRES_SECONDS,
        broker_connection_retry_on_startup=True,
        broker_connection_max_retries=10,
        task_default_retry_delay=15,
        task_annotations={"*": {"max_retries": WORKER_MAX_RETRIES}},
        beat_schedule=build_celery_beat_schedule(),
    )
    return app


celery_app = create_celery_app()
