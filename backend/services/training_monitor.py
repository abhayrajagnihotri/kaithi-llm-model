"""Training job monitor — auto-create jobs when threshold and quality are met."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.config.settings import get_settings
from backend.config.training import get_training_config
from backend.models.dataset import Dataset, DatasetStatus
from backend.models.training_job import ACTIVE_TRAINING_STATUSES, TrainingJob, TrainingJobStatus
from backend.services.training_lock import get_training_lock

logger = logging.getLogger(__name__)


class TrainingMonitorService:
    """Monitor READY_FOR_TRAINING datasets and enqueue training jobs."""

    def count_eligible_datasets(self, db: Session) -> int:
        config = get_training_config()
        min_score = config.min_score_fraction()
        return (
            db.scalar(
                select(func.count())
                .select_from(Dataset)
                .where(
                    Dataset.status == DatasetStatus.READY_FOR_TRAINING,
                    Dataset.validation_score.is_not(None),
                    Dataset.validation_score >= min_score,
                )
            )
            or 0
        )

    def has_active_job(self, db: Session) -> bool:
        active_count = (
            db.scalar(
                select(func.count())
                .select_from(TrainingJob)
                .where(TrainingJob.status.in_(tuple(ACTIVE_TRAINING_STATUSES)))
            )
            or 0
        )
        return active_count > 0

    def check_training_condition(self, db: Session) -> dict:
        """Evaluate whether a new training job should be created."""
        config = get_training_config()
        eligible = self.count_eligible_datasets(db)

        result = {
            "training_enabled": config.enabled,
            "eligible_datasets": eligible,
            "threshold": config.threshold,
            "min_validation_score": config.min_validation_score,
            "threshold_met": eligible >= config.threshold,
            "active_job_exists": self.has_active_job(db),
            "lock_held": get_training_lock().is_locked(),
            "job_created": False,
            "job_id": None,
        }

        if not config.enabled:
            logger.info("Training automation disabled — skipping monitor check.")
            return result

        if not result["threshold_met"]:
            logger.info(
                "Training threshold not met (%d/%d eligible datasets).",
                eligible,
                config.threshold,
            )
            return result

        if result["active_job_exists"] or result["lock_held"]:
            logger.info("Active training job or lock exists — skipping auto-trigger.")
            return result

        job = self.create_training_job(db)
        if job:
            result["job_created"] = True
            result["job_id"] = job.id
            self._dispatch_training(job.id)

        return result

    def create_training_job(self, db: Session) -> TrainingJob | None:
        """Create a training job and snapshot eligible datasets."""
        config = get_training_config()
        lock = get_training_lock()

        eligible_datasets = list(
            db.scalars(
                select(Dataset)
                .where(
                    Dataset.status == DatasetStatus.READY_FOR_TRAINING,
                    Dataset.validation_score.is_not(None),
                    Dataset.validation_score >= config.min_score_fraction(),
                )
                .order_by(Dataset.created_at.asc())
            )
        )

        if len(eligible_datasets) < config.threshold:
            return None

        settings = get_settings()
        now = datetime.now(timezone.utc)
        sequence = (db.scalar(select(func.count()).select_from(TrainingJob)) or 0) + 1
        public_job_id = f"training_job_{sequence:03d}"
        dataset_version = now.strftime("%Y%m%d") + f"-v{sequence:03d}"

        job = TrainingJob(
            job_id=public_job_id,
            dataset_count=len(eligible_datasets),
            dataset_version=dataset_version,
            status=TrainingJobStatus.CREATED,
            started_at=now,
            model_version=settings.model_version,
            progress=0.0,
            dataset_ids_json=json.dumps([dataset.id for dataset in eligible_datasets]),
        )
        db.add(job)
        db.flush()

        if not lock.acquire(job.id):
            db.rollback()
            logger.warning("Could not acquire training lock for job %s", job.id)
            return None

        for dataset in eligible_datasets:
            dataset.status = DatasetStatus.USED_FOR_TRAINING

        self._append_log(job, "Training job created and dataset snapshot taken.")
        db.commit()
        db.refresh(job)

        logger.info(
            "Created %s with %d datasets (version=%s)",
            public_job_id,
            len(eligible_datasets),
            dataset_version,
        )
        return job

    def evaluate(self, db: Session) -> TrainingJob | None:
        """Backward-compatible hook used after dataset processing."""
        result = self.check_training_condition(db)
        if not result["job_created"] or not result["job_id"]:
            return None
        return db.get(TrainingJob, result["job_id"])

    @staticmethod
    def _dispatch_training(job_db_id: str) -> None:
        try:
            from backend.workers.training_tasks import start_training_job

            start_training_job.delay(job_db_id)
        except Exception as exc:
            logger.warning(
                "Could not queue training worker (%s) — running synchronously.",
                exc,
            )
            from backend.workers.training_tasks import start_training_job

            start_training_job(job_db_id)

    @staticmethod
    def _append_log(job: TrainingJob, message: str) -> None:
        timestamp = datetime.now(timezone.utc).isoformat()
        entry = f"[{timestamp}] {message}"
        if job.training_logs:
            job.training_logs = job.training_logs + "\n" + entry
        else:
            job.training_logs = entry
