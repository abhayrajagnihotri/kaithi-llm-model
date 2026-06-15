"""Model registry service — register and query trained models."""

from __future__ import annotations

import logging
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.model_registry import ModelRegistry, ModelRegistryStatus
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
        evaluation_report_path: Optional[str] = None,
        promote_to_production: bool = False,
    ) -> ModelRegistry:
        if promote_to_production:
            for existing in db.scalars(
                select(ModelRegistry).where(
                    ModelRegistry.model_name == model_name,
                    ModelRegistry.status == ModelRegistryStatus.PRODUCTION,
                )
            ):
                existing.status = ModelRegistryStatus.ARCHIVED

        entry = ModelRegistry(
            model_name=model_name,
            version=version,
            path=path,
            accuracy=accuracy,
            training_job_id=training_job_id,
            evaluation_report_path=evaluation_report_path,
            status=ModelRegistryStatus.PRODUCTION if promote_to_production else ModelRegistryStatus.STAGING,
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        logger.info(
            "Registered model %s v%s (accuracy=%.2f, status=%s)",
            model_name,
            version,
            accuracy,
            entry.status.value,
        )
        return entry

    def list_models(self, db: Session, limit: int = 20) -> list[ModelRegistry]:
        return list(
            db.scalars(
                select(ModelRegistry).order_by(ModelRegistry.created_at.desc()).limit(limit)
            )
        )

    def get_production_model(self, db: Session, model_name: str) -> ModelRegistry | None:
        return db.scalar(
            select(ModelRegistry).where(
                ModelRegistry.model_name == model_name,
                ModelRegistry.status == ModelRegistryStatus.PRODUCTION,
            )
        )

    def register_from_job(
        self,
        db: Session,
        job: TrainingJob,
        *,
        model_name: str,
        promote_to_production: bool = True,
    ) -> ModelRegistry:
        if job.accuracy_score is None or not job.output_model_path:
            raise ValueError("Training job missing accuracy or output path.")
        return self.register_model(
            db,
            model_name=model_name,
            version=job.model_version,
            path=job.output_model_path,
            accuracy=job.accuracy_score,
            training_job_id=job.id,
            evaluation_report_path=job.evaluation_report_path,
            promote_to_production=promote_to_production,
        )
