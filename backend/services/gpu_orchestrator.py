"""GPU orchestration — dispatches training to local or multi-cloud orchestrator."""

from __future__ import annotations

import logging

from backend.models.database import SessionLocal
from backend.services.training_orchestrator import TrainingOrchestratorService

logger = logging.getLogger(__name__)


class GpuOrchestratorService:
    """Bridge between training_job_service and the training orchestrator."""

    def dispatch_training(self, job_db_id: str) -> None:
        """Queue orchestration via Celery (async) or run synchronously on failure."""
        from backend.workers.gpu_training_tasks import run_gpu_training_job

        try:
            run_gpu_training_job.delay(job_db_id)
            logger.info("Dispatched training orchestration for job %s", job_db_id)
        except Exception as exc:
            logger.warning("Celery unavailable (%s) — running orchestrator synchronously.", exc)
            db = SessionLocal()
            try:
                TrainingOrchestratorService().run(db, job_db_id)
            finally:
                db.close()

    @staticmethod
    def terminate_active_instance() -> None:
        """Legacy hook — per-job cleanup is handled by TrainingOrchestratorService."""
        logger.debug("terminate_active_instance is handled per-job by the orchestrator.")
