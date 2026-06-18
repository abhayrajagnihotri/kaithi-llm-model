"""GPU training Celery tasks — dispatched only by admin manual trigger."""

from __future__ import annotations

import logging

from backend.models.database import SessionLocal
from backend.services.gpu_training_pipeline import GpuTrainingPipelineService
from backend.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="training.run_gpu_job", bind=True, max_retries=1)
def run_gpu_training_job(self, job_db_id: str) -> dict:
    """Execute LoRA fine-tuning for an admin-created job.

    This task is dispatched exclusively from ``POST /api/training/start``.
    It is never scheduled or auto-triggered.
    """
    db = SessionLocal()
    try:
        logger.info("GPU training task started for job %s", job_db_id)
        return GpuTrainingPipelineService().run(db, job_db_id)
    except Exception as exc:
        logger.exception("GPU training task failed for %s", job_db_id)
        raise self.retry(exc=exc, countdown=60) from exc
    finally:
        db.close()
