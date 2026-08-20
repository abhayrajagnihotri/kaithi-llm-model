"""GPU training Celery tasks — dispatched only by admin manual trigger."""

from __future__ import annotations

import logging

from backend.config.settings import get_settings
from backend.models.database import SessionLocal
from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.training_retry import is_retryable_training_failure
from backend.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

_RETRY_DELAYS = (10, 30, 120)


@celery_app.task(name="training.run_gpu_job", bind=True, max_retries=3)
def run_gpu_training_job(self, job_db_id: str) -> dict:
    """Execute training orchestration for an admin-created job."""
    from backend.services.training_orchestrator import TrainingOrchestratorService

    settings = get_settings()
    db = SessionLocal()
    try:
        logger.info("Training orchestration started for job %s", job_db_id)
        result = TrainingOrchestratorService().run(db, job_db_id)
        if result.get("success"):
            return result

        error = str(result.get("error", "Training failed"))
        job = db.get(TrainingJob, job_db_id)
        if job and is_retryable_training_failure(error):
            job.retry_count = (job.retry_count or 0) + 1
            job.last_error = error
            job.status = TrainingJobStatus.CREATED
            job.error_message = None
            job.completed_at = None
            db.commit()
            if job.retry_count <= settings.training_max_retries:
                delay = _RETRY_DELAYS[min(job.retry_count - 1, len(_RETRY_DELAYS) - 1)]
                logger.warning(
                    "Retrying training job %s in %ss (attempt %s/%s): %s",
                    job_db_id,
                    delay,
                    job.retry_count,
                    settings.training_max_retries,
                    error,
                )
                raise self.retry(exc=RuntimeError(error), countdown=delay)
        return result
    except Exception as exc:
        logger.exception("Training orchestration failed for %s", job_db_id)
        job = db.get(TrainingJob, job_db_id)
        if job and is_retryable_training_failure(str(exc)):
            job.retry_count = (job.retry_count or 0) + 1
            job.last_error = str(exc)
            db.commit()
            if job.retry_count <= settings.training_max_retries:
                delay = _RETRY_DELAYS[min(job.retry_count - 1, len(_RETRY_DELAYS) - 1)]
                raise self.retry(exc=exc, countdown=delay) from exc
        raise
    finally:
        db.close()
