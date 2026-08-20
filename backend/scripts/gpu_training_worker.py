#!/usr/bin/env python3
"""Standalone GPU training worker — polls for queued jobs and executes them.

Run on a GPU machine when Celery is not available:

    python -m backend.scripts.gpu_training_worker

The worker remains idle until an admin creates a job via the dashboard
(POST /api/training/start). It never starts training on its own.
"""

from __future__ import annotations

import logging
import signal
import sys
import time

from sqlalchemy import select

from backend.config.training import get_training_config
from backend.models.database import SessionLocal
from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.gpu_training_pipeline import GpuTrainingPipelineService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("gpu_training_worker")

_running = True


def _handle_signal(_signum, _frame) -> None:
    global _running
    _running = False
    logger.info("Shutdown signal received — stopping after current job.")


def _find_queued_job(db) -> TrainingJob | None:
    return db.scalar(
        select(TrainingJob)
        .where(TrainingJob.status == TrainingJobStatus.CREATED)
        .order_by(TrainingJob.created_at.asc())
    )


def main() -> int:
    config = get_training_config()
    poll_seconds = config.gpu_worker_poll_seconds

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    logger.info(
        "GPU training worker started (poll=%ds, simulation=%s). "
        "Waiting for admin-triggered jobs…",
        poll_seconds,
        config.simulation_mode,
    )

    while _running:
        db = SessionLocal()
        try:
            job = _find_queued_job(db)
            if job is None:
                time.sleep(poll_seconds)
                continue

            logger.info("Picked up queued job %s — starting training.", job.job_id)
            result = GpuTrainingPipelineService().run(db, job.id)
            if result.get("success"):
                logger.info("Job %s completed successfully.", job.job_id)
            else:
                logger.error("Job %s failed: %s", job.job_id, result.get("error"))
        except Exception:
            logger.exception("Worker loop error")
            time.sleep(poll_seconds)
        finally:
            db.close()

    logger.info("GPU training worker stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
