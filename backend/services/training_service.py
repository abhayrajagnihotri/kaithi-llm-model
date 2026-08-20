"""Training API query layer."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config.training import get_training_config
from backend.models.training_job import ACTIVE_TRAINING_STATUSES, TrainingJob, TrainingJobStatus
from backend.services.training_monitor import TrainingMonitorService


class TrainingService:
    def get_current_status(self, db: Session) -> dict:
        job = db.scalar(
            select(TrainingJob)
            .where(TrainingJob.status.in_(tuple(ACTIVE_TRAINING_STATUSES)))
            .order_by(TrainingJob.started_at.desc())
        )
        if job is None:
            job = db.scalar(
                select(TrainingJob)
                .where(TrainingJob.status == TrainingJobStatus.COMPLETED)
                .order_by(TrainingJob.completed_at.desc())
            )

        monitor = TrainingMonitorService()
        eligible = monitor.count_eligible_datasets(db)
        config = get_training_config()

        if job is None:
            return {
                "active": False,
                "current_job": None,
                "eligible_datasets": eligible,
                "threshold": config.threshold,
                "training_enabled": config.enabled,
            }

        return {
            "active": job.status in ACTIVE_TRAINING_STATUSES,
            "current_job": job,
            "eligible_datasets": eligible,
            "threshold": config.threshold,
            "training_enabled": config.enabled,
        }

    def list_history(self, db: Session, limit: int = 20) -> list[TrainingJob]:
        return list(
            db.scalars(
                select(TrainingJob).order_by(TrainingJob.started_at.desc()).limit(limit)
            )
        )

    def manual_start(self, db: Session) -> dict:
        monitor = TrainingMonitorService()
        return monitor.check_training_condition(db)
