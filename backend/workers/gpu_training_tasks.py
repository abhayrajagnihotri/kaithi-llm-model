"""GPU training Celery tasks — dispatched only by admin manual trigger."""

from __future__ import annotations

import logging

from backend.models.database import SessionLocal
from backend.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="training.run_gpu_job", bind=True, max_retries=1)
def run_gpu_training_job(self, job_db_id: str) -> dict:
    """Execute training orchestration for an admin-created job."""
    from backend.services.training_orchestrator import TrainingOrchestratorService

    db = SessionLocal()
    try:
        logger.info("Training orchestration started for job %s", job_db_id)
        result = TrainingOrchestratorService().run(db, job_db_id)
        return result
    except Exception as exc:
        logger.exception("Training orchestration failed for %s", job_db_id)
        raise self.retry(exc=exc, countdown=60) from exc
    finally:
        db.close()
