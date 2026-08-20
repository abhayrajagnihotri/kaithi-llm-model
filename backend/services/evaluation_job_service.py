"""Evaluation job management — explicit admin-triggered evaluation only."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models.dataset_version import DatasetVersion, DatasetVersionStatus
from backend.models.evaluation_job import EvaluationJob, EvaluationJobStatus
from backend.models.model_registry import ModelRegistry, ModelRegistryStatus

logger = logging.getLogger(__name__)

EVALUATABLE_MODEL_STATUSES = {
    ModelRegistryStatus.TRAINED,
    ModelRegistryStatus.STAGING,
    ModelRegistryStatus.EVALUATION_COMPLETED,
    ModelRegistryStatus.APPROVED,
    ModelRegistryStatus.NEEDS_REVIEW,
    ModelRegistryStatus.EVALUATION_PENDING,
}

ACTIVE_EVALUATION_STATUSES = {
    EvaluationJobStatus.QUEUED,
    EvaluationJobStatus.RUNNING,
}


class EvaluationJobError(Exception):
    """Raised when an evaluation job operation is invalid."""


class EvaluationJobService:
    def start_evaluation(
        self,
        db: Session,
        *,
        model_version: str,
        evaluation_dataset: str,
        created_by: str | None = None,
        dispatch: bool = True,
    ) -> EvaluationJob:
        model = self._resolve_model(db, model_version)
        if model is None:
            raise EvaluationJobError(f"Model '{model_version}' not found.")
        if model.status not in EVALUATABLE_MODEL_STATUSES:
            raise EvaluationJobError(
                f"Model '{model_version}' is not ready for evaluation (status={model.status.value})."
            )
        if not model.path:
            raise EvaluationJobError(f"Model '{model_version}' has no checkpoint path.")

        dataset = self._resolve_dataset_version(db, evaluation_dataset)
        if dataset is None:
            raise EvaluationJobError(f"Evaluation dataset '{evaluation_dataset}' not found.")
        if dataset.status != DatasetVersionStatus.READY:
            raise EvaluationJobError(
                f"Evaluation dataset '{evaluation_dataset}' is not ready (status={dataset.status.value})."
            )
        if not (dataset.test_path or dataset.validation_path):
            raise EvaluationJobError(
                f"Evaluation dataset '{evaluation_dataset}' has no test or validation split."
            )

        if self._has_active_job(db):
            raise EvaluationJobError("Another evaluation job is already active.")

        job = self._create_job_record(
            db,
            model=model,
            dataset=dataset,
            created_by=created_by,
        )

        model.status = ModelRegistryStatus.EVALUATION_PENDING
        model.updated_at = datetime.now(timezone.utc)
        db.commit()

        if dispatch:
            self._dispatch_evaluation(job.id)

        return job

    def list_jobs(self, db: Session, limit: int = 50) -> list[EvaluationJob]:
        return list(
            db.scalars(
                select(EvaluationJob).order_by(EvaluationJob.created_at.desc()).limit(limit)
            )
        )

    def get_job(self, db: Session, evaluation_id: str) -> EvaluationJob | None:
        return db.get(EvaluationJob, evaluation_id) or db.scalar(
            select(EvaluationJob).where(EvaluationJob.evaluation_id == evaluation_id)
        )

    def list_evaluable_models(self, db: Session, limit: int = 50) -> list[ModelRegistry]:
        return list(
            db.scalars(
                select(ModelRegistry)
                .where(ModelRegistry.status.in_(tuple(EVALUATABLE_MODEL_STATUSES)))
                .order_by(ModelRegistry.created_at.desc())
                .limit(limit)
            )
        )

    def _create_job_record(
        self,
        db: Session,
        *,
        model: ModelRegistry,
        dataset: DatasetVersion,
        created_by: str | None,
    ) -> EvaluationJob:
        sequence = (db.scalar(select(func.count()).select_from(EvaluationJob)) or 0) + 1
        public_id = f"evaluation_job_{sequence:03d}"
        label = model.model_name if model.model_name else model.version

        job = EvaluationJob(
            evaluation_id=public_id,
            model_id=model.id,
            model_version=label,
            evaluation_dataset=dataset.version,
            dataset_version_id=dataset.id,
            status=EvaluationJobStatus.QUEUED,
            progress=0.0,
            created_by=created_by,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        logger.info(
            "Evaluation job %s queued for model=%s dataset=%s",
            public_id,
            label,
            dataset.version,
        )
        return job

    def _has_active_job(self, db: Session) -> bool:
        count = (
            db.scalar(
                select(func.count())
                .select_from(EvaluationJob)
                .where(EvaluationJob.status.in_(tuple(ACTIVE_EVALUATION_STATUSES)))
            )
            or 0
        )
        return count > 0

    @staticmethod
    def _dispatch_evaluation(job_db_id: str) -> None:
        try:
            from backend.workers.evaluation_tasks import run_evaluation_job

            run_evaluation_job.delay(job_db_id)
            logger.info("Dispatched evaluation task for job %s", job_db_id)
        except Exception as exc:
            logger.warning(
                "Could not queue evaluation worker (%s) — running synchronously.", exc
            )
            from backend.workers.evaluation_tasks import run_evaluation_job

            run_evaluation_job(job_db_id)

    @staticmethod
    def _resolve_model(db: Session, model_version: str) -> ModelRegistry | None:
        needle = model_version.strip()
        by_version = db.scalar(
            select(ModelRegistry).where(ModelRegistry.version == needle)
        )
        if by_version:
            return by_version

        by_name = db.scalars(
            select(ModelRegistry)
            .where(ModelRegistry.model_name == needle)
            .order_by(ModelRegistry.created_at.desc())
        ).first()
        if by_name:
            return by_name

        return db.scalars(
            select(ModelRegistry)
            .where(ModelRegistry.model_name.ilike(f"%{needle}%"))
            .order_by(ModelRegistry.created_at.desc())
        ).first()

    @staticmethod
    def _resolve_dataset_version(db: Session, evaluation_dataset: str) -> DatasetVersion | None:
        return db.scalar(
            select(DatasetVersion).where(DatasetVersion.version == evaluation_dataset.strip())
        )

    @staticmethod
    def metrics_dict(job: EvaluationJob) -> dict | None:
        if not job.metrics_json:
            return None
        try:
            payload = json.loads(job.metrics_json)
        except json.JSONDecodeError:
            return None
        return payload if isinstance(payload, dict) else None
