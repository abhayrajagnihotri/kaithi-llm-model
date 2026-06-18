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
        result = GpuTrainingPipelineService().run(db, job_db_id)
        _maybe_terminate_gpu_instance()
        return result
    except Exception as exc:
        logger.exception("GPU training task failed for %s", job_db_id)
        raise self.retry(exc=exc, countdown=60) from exc
    finally:
        db.close()


def _maybe_terminate_gpu_instance() -> None:
    """Optionally tear down cloud GPU instances after job completion."""
    from backend.config.settings import get_settings
    from backend.services.gpu_orchestrator import GpuOrchestratorService

    settings = get_settings()
    if not settings.gpu_terminate_on_complete:
        return
    if settings.gpu_provider.strip().lower() == "local":
        return
    try:
        GpuOrchestratorService.terminate_active_instance()
    except Exception:
        logger.exception("Failed to terminate GPU instance after training")
