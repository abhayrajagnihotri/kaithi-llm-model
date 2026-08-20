"""Model registry service — register and query trained models."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.model_registry import (
    ACTIVE_DEPLOYED_STATUSES,
    ModelRegistry,
    ModelRegistryStatus,
)
from backend.models.training_job import TrainingJob

logger = logging.getLogger(__name__)


class ModelRegistryService:
    def register_model(
        self,
        db: Session,
        *,
        model_name: str,
        version: str,
        path: str,
        accuracy: float,
        training_job_id: str,
        dataset_version: Optional[str] = None,
        evaluation_report_path: Optional[str] = None,
        promote_to_production: bool = False,
        status: ModelRegistryStatus | None = None,
    ) -> ModelRegistry:
        if promote_to_production:
            for existing in db.scalars(
                select(ModelRegistry).where(
                    ModelRegistry.model_name == model_name,
                    ModelRegistry.status.in_(tuple(ACTIVE_DEPLOYED_STATUSES)),
                )
            ):
                existing.status = ModelRegistryStatus.ARCHIVED
                existing.deployed_at = None

        resolved_status = status or (
            ModelRegistryStatus.DEPLOYED if promote_to_production else ModelRegistryStatus.STAGING
        )
        now = datetime.now(timezone.utc)

        entry = ModelRegistry(
            model_name=model_name,
            version=version,
            path=path,
            accuracy=accuracy,
            training_job_id=training_job_id,
            dataset_version=dataset_version,
            evaluation_report_path=evaluation_report_path,
            status=resolved_status,
            deployed_at=now if resolved_status in ACTIVE_DEPLOYED_STATUSES else None,
            updated_at=now,
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        logger.info(
            "Registered model %s v%s (accuracy=%.2f, status=%s, path=%s)",
            model_name,
            version,
            accuracy,
            entry.status.value,
            path,
        )
        return entry

    def list_models(self, db: Session, limit: int = 100) -> list[ModelRegistry]:
        return list(
            db.scalars(
                select(ModelRegistry).order_by(ModelRegistry.created_at.desc()).limit(limit)
            )
        )

    def get_deployed_model(self, db: Session, model_name: str) -> ModelRegistry | None:
        return db.scalars(
            select(ModelRegistry)
            .where(
                ModelRegistry.model_name == model_name,
                ModelRegistry.status.in_(tuple(ACTIVE_DEPLOYED_STATUSES)),
            )
            .order_by(ModelRegistry.deployed_at.desc(), ModelRegistry.created_at.desc())
        ).first()

    def get_production_model(self, db: Session, model_name: str) -> ModelRegistry | None:
        """Backward-compatible alias for get_deployed_model."""
        return self.get_deployed_model(db, model_name)

    def register_from_job(
        self,
        db: Session,
        job: TrainingJob,
        *,
        model_name: str,
        promote_to_production: bool = False,
        status: ModelRegistryStatus | None = None,
        base_model: str | None = None,
        gpu_used: str | None = None,
    ) -> ModelRegistry:
        if not job.output_model_path:
            raise ValueError("Training job missing output path.")
        entry = self.register_model(
            db,
            model_name=model_name,
            version=job.model_version,
            path=job.output_model_path,
            accuracy=job.accuracy_score or 0.0,
            training_job_id=job.id,
            dataset_version=job.dataset_version,
            evaluation_report_path=job.evaluation_report_path,
            promote_to_production=promote_to_production,
            status=status,
        )
        entry.base_model = base_model
        entry.checkpoint_path = job.checkpoint_path or job.output_model_path
        entry.gpu_used = gpu_used
        entry.training_logs = job.training_logs
        entry.training_status = "READY"
        entry.deployment_status = entry.status.value
        db.commit()
        db.refresh(entry)
        return entry

    def get_model(self, db: Session, model_id: str) -> ModelRegistry | None:
        return db.get(ModelRegistry, model_id)
