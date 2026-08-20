"""Persist and query training checkpoints."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.training_checkpoint import TrainingCheckpoint

logger = logging.getLogger(__name__)


class TrainingCheckpointService:
    def record(
        self,
        db: Session,
        *,
        training_job_id: str,
        path: str,
        step: int,
        epoch: int | None = None,
        loss: float | None = None,
    ) -> TrainingCheckpoint:
        row = TrainingCheckpoint(
            training_job_id=training_job_id,
            path=path,
            step=step,
            epoch=epoch,
            loss=loss,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        logger.info(
            "Recorded checkpoint job=%s step=%s path=%s",
            training_job_id,
            step,
            path,
        )
        return row

    def list_for_job(self, db: Session, training_job_id: str) -> list[dict[str, Any]]:
        rows = db.scalars(
            select(TrainingCheckpoint)
            .where(TrainingCheckpoint.training_job_id == training_job_id)
            .order_by(TrainingCheckpoint.step.asc())
        )
        return [
            {
                "id": row.id,
                "training_job_id": row.training_job_id,
                "path": row.path,
                "step": row.step,
                "epoch": row.epoch,
                "loss": row.loss,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ]

    def latest(self, db: Session, training_job_id: str) -> TrainingCheckpoint | None:
        return db.scalars(
            select(TrainingCheckpoint)
            .where(TrainingCheckpoint.training_job_id == training_job_id)
            .order_by(TrainingCheckpoint.step.desc())
            .limit(1)
        ).first()
