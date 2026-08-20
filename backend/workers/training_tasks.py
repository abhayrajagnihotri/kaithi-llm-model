"""Training pipeline Celery tasks."""

from __future__ import annotations

import logging

from backend.models.database import SessionLocal
from backend.services.training_monitor import TrainingMonitorService
from backend.services.training_pipeline import TrainingPipelineService
from backend.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="training.check_condition")
def check_training_condition() -> dict:
    """Scheduled monitor task — runs hourly via Celery Beat."""
    db = SessionLocal()
    try:
        monitor = TrainingMonitorService()
        return monitor.check_training_condition(db)
    finally:
        db.close()


@celery_app.task(name="training.start_job", bind=True, max_retries=2)
def start_training_job(self, job_db_id: str) -> dict:
    """Execute full training pipeline for a created job."""
    db = SessionLocal()
    try:
        return TrainingPipelineService().run(db, job_db_id)
    except Exception as exc:
        logger.exception("Training job task failed for %s", job_db_id)
        raise self.retry(exc=exc, countdown=120) from exc
    finally:
        db.close()
