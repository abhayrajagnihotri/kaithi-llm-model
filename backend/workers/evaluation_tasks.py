"""Evaluation Celery tasks — dispatched only by admin manual trigger."""

from __future__ import annotations

import logging

from backend.models.database import SessionLocal
from backend.services.evaluation_pipeline import EvaluationPipelineService
from backend.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="evaluation.run_job", bind=True, max_retries=1)
def run_evaluation_job(self, job_db_id: str) -> dict:
    """Execute model evaluation for an admin-created job.

    This task is dispatched exclusively from ``POST /api/evaluation/start``.
    It is never scheduled or auto-triggered.
    """
    db = SessionLocal()
    try:
        logger.info("Evaluation task started for job %s", job_db_id)
        return EvaluationPipelineService().run(db, job_db_id)
    except Exception as exc:
        logger.exception("Evaluation task failed for %s", job_db_id)
        raise self.retry(exc=exc, countdown=30) from exc
    finally:
        db.close()
