"""Celery application factory with Beat schedule for training automation."""

from __future__ import annotations

from celery import Celery

from backend.config.settings import get_settings
from backend.config.training import get_training_config

settings = get_settings()
training_config = get_training_config()

celery_app = Celery(
    "kaithi_worker",
    broker=settings.broker_url,
    backend=settings.result_backend,
    include=[
        "backend.workers.dataset_tasks",
        "backend.workers.training_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "check-training-condition-hourly": {
            "task": "training.check_condition",
            "schedule": float(training_config.beat_interval_seconds),
        },
    },
)
