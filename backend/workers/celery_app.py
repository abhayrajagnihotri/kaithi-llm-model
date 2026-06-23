"""Celery application factory.

Dataset processing tasks run on the general worker. GPU training tasks are
dispatched only when an admin manually triggers POST /api/training/start —
there is no scheduled or automatic training in the beat schedule.
"""

from __future__ import annotations

from celery import Celery

from backend.config.settings import get_settings
from backend.utils.huggingface_auth import configure_huggingface_auth

settings = get_settings()
configure_huggingface_auth()

celery_app = Celery(
    "kaithi_worker",
    broker=settings.broker_url,
    backend=settings.result_backend,
    include=[
        "backend.workers.dataset_tasks",
        "backend.workers.training_tasks",
        "backend.workers.gpu_training_tasks",
        "backend.workers.gpu_lifecycle_tasks",
        "backend.workers.evaluation_tasks",
        "backend.workers.model_download_tasks",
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
    # No automatic training schedule — training starts only via admin action.
    beat_schedule={},
)
