"""Celery application package entrypoint (`celery -A app.worker`)."""

from app.worker.celery_app import celery_app

app = celery_app

__all__ = ["app", "celery_app"]
