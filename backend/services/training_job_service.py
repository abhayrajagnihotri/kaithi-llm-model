"""Training job management — explicit admin-triggered jobs only.

Jobs are created in the ``CREATED`` (queued) state. GPU training begins only
when an admin calls :meth:`TrainingJobService.start_training`, which dispatches
the job to the GPU worker. No automatic or scheduled training.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.config.settings import get_settings
from backend.config.training import FineTuneConfig, get_training_config
from backend.models.dataset_version import DatasetVersion, DatasetVersionStatus
from backend.models.training_job import (
    ACTIVE_TRAINING_STATUSES,
    TERMINAL_TRAINING_STATUSES,
    TrainingJob,
    TrainingJobStatus,
)

logger = logging.getLogger(__name__)


class TrainingJobError(Exception):
    """Raised when a training job operation is invalid."""


class TrainingJobService:
    def start_training(
        self,
        db: Session,
        *,
        model_name: str,
        dataset_version: str | None = None,
        dataset_version_id: str | None = None,
        training_config: dict[str, Any] | None = None,
        created_by: str | None = None,
        dispatch: bool = True,
        cloud_provider_id: str | None = None,
        gpu_catalog_id: str | None = None,
        gpu_instance_id: str | None = None,
    ) -> TrainingJob:
        """Admin manual trigger — create job and optionally dispatch to GPU worker."""
        version = self._resolve_version(db, dataset_version_id, dataset_version)
        if version is None:
            raise TrainingJobError("Dataset version not found.")
        if version.status != DatasetVersionStatus.READY:
            raise TrainingJobError(
                f"Dataset version '{version.version}' is not ready (status={version.status.value})."
            )
        if not version.train_path:
            raise TrainingJobError(
                f"Dataset version '{version.version}' has no train.jsonl in storage."
            )

        if self._has_active_job(db):
            raise TrainingJobError("Another training job is already active.")

        from backend.services.training_preflight import TrainingPreflightService

        TrainingPreflightService().validate_start(
            db,
            version=version,
            gpu_instance_id=gpu_instance_id,
            created_by=created_by,
        )

        fine_tune = FineTuneConfig.from_dict(training_config)
        job = self._create_job_record(
            db,
            version=version,
            model_name=model_name,
            fine_tune=fine_tune,
            created_by=created_by,
            cloud_provider_id=cloud_provider_id,
            gpu_catalog_id=gpu_catalog_id,
            gpu_instance_id=gpu_instance_id,
        )

        if dispatch:
            self._dispatch_gpu_training(job.id)

        return job

    def create_job(
        self,
        db: Session,
        *,
        model_name: str,
        dataset_version_id: str | None = None,
        dataset_version: str | None = None,
        training_type: str = "fine_tune",
        created_by: str | None = None,
    ) -> TrainingJob:
        """Create a queued training job bound to a ready dataset version.

        Validates the dataset version exists and is READY before queuing.
        """
        version = self._resolve_version(db, dataset_version_id, dataset_version)
        if version is None:
            raise TrainingJobError("Dataset version not found.")
        if version.status != DatasetVersionStatus.READY:
            raise TrainingJobError(
                f"Dataset version '{version.version}' is not ready (status={version.status.value})."
            )

        job = self._create_job_record(
            db,
            version=version,
            model_name=model_name.strip(),
            fine_tune=get_training_config().fine_tune_defaults,
            created_by=created_by,
            training_type=(training_type or "fine_tune").strip(),
        )
        logger.info("Created training job %s for dataset version %s", job.job_id, version.version)
        return job

    def list_jobs(
        self, db: Session, *, limit: int = 50, created_by: str | None = None
    ) -> list[TrainingJob]:
        query = select(TrainingJob).order_by(TrainingJob.created_at.desc()).limit(limit)
        if created_by:
            query = query.where(TrainingJob.created_by == created_by)
        return list(db.scalars(query))

    def assert_job_access(self, job: TrainingJob, user_id: str, *, is_admin: bool) -> None:
        if is_admin:
            return
        if job.created_by and job.created_by != user_id:
            raise TrainingJobError("You do not have access to this training job.")

    def get_job(self, db: Session, job_id: str) -> TrainingJob | None:
        return db.get(TrainingJob, job_id) or db.scalar(
            select(TrainingJob).where(TrainingJob.job_id == job_id)
        )

    def update_status(
        self,
        db: Session,
        job_id: str,
        *,
        status: str,
        progress: float | None = None,
        error_message: str | None = None,
        checkpoint_path: str | None = None,
        accuracy_score: float | None = None,
        message: str | None = None,
    ) -> TrainingJob:
        """Advance a job's status — intended for the future GPU worker."""
        job = self.get_job(db, job_id)
        if job is None:
            raise TrainingJobError("Training job not found.")

        try:
            new_status = TrainingJobStatus(status)
        except ValueError as exc:
            raise TrainingJobError(f"Invalid training status '{status}'.") from exc

        if job.status in TERMINAL_TRAINING_STATUSES:
            raise TrainingJobError(
                f"Job is already terminal (status={job.status.value}); cannot update."
            )

        now = datetime.now(timezone.utc)
        if job.started_at is None and new_status in ACTIVE_TRAINING_STATUSES:
            job.started_at = now
        if new_status in TERMINAL_TRAINING_STATUSES:
            job.completed_at = now

        job.status = new_status
        if progress is not None:
            job.progress = max(0.0, min(100.0, progress))
        if error_message is not None:
            job.error_message = error_message
        if checkpoint_path is not None:
            job.checkpoint_path = checkpoint_path
        if accuracy_score is not None:
            job.accuracy_score = accuracy_score

        self._append_log(job, message or f"Status updated to {new_status.value}.")
        db.commit()
        db.refresh(job)
        return job

    def cancel_job(self, db: Session, job_id: str) -> TrainingJob:
        job = self.get_job(db, job_id)
        if job is None:
            raise TrainingJobError("Training job not found.")
        if job.status in TERMINAL_TRAINING_STATUSES:
            raise TrainingJobError(
                f"Job cannot be cancelled (status={job.status.value})."
            )
        job.status = TrainingJobStatus.CANCELLED
        job.completed_at = datetime.now(timezone.utc)
        self._append_log(job, "Job cancelled by admin.")
        db.commit()
        db.refresh(job)

        try:
            from backend.services.training_lock import get_training_lock

            get_training_lock().release(job.id)
        except Exception:  # pragma: no cover - lock release is best-effort
            pass
        return job

    def pause_job(self, db: Session, job_id: str) -> TrainingJob:
        job = self.get_job(db, job_id)
        if job is None:
            raise TrainingJobError("Training job not found.")
        if job.status != TrainingJobStatus.TRAINING_RUNNING:
            raise TrainingJobError(
                f"Only running jobs can be paused (status={job.status.value})."
            )
        job.status = TrainingJobStatus.PAUSED
        job.paused_at = datetime.now(timezone.utc)
        self._append_log(job, "Training paused by admin.")
        db.commit()
        db.refresh(job)
        return job

    def resume_job(self, db: Session, job_id: str) -> TrainingJob:
        job = self.get_job(db, job_id)
        if job is None:
            raise TrainingJobError("Training job not found.")
        if job.status == TrainingJobStatus.PAUSED:
            job.status = TrainingJobStatus.TRAINING_RUNNING
            job.paused_at = None
            self._append_log(job, "Training resumed by admin.")
            db.commit()
            db.refresh(job)
            self._dispatch_gpu_training(job.id)
            return job

        if job.status == TrainingJobStatus.FAILED and job.checkpoint_path:
            job.status = TrainingJobStatus.CREATED
            job.error_message = None
            job.failure_reason = None
            job.last_error = None
            job.completed_at = None
            self._append_log(job, "Training resumed from checkpoint.")
            db.commit()
            db.refresh(job)
            self._dispatch_gpu_training(job.id)
            return job

        raise TrainingJobError(
            f"Only paused jobs or failed jobs with a checkpoint can be resumed "
            f"(status={job.status.value})."
        )

    def get_model_download_url(self, db: Session, job_id: str, *, expires_in: int = 3600) -> str:
        job = self.get_job(db, job_id)
        if job is None:
            raise TrainingJobError("Training job not found.")
        storage_path = job.output_model_path or job.checkpoint_path
        if not storage_path:
            raise TrainingJobError("Training job has no uploaded model artifact.")
        if job.status != TrainingJobStatus.COMPLETED:
            raise TrainingJobError("Model download is available only for completed jobs.")
        from backend.services.storage import StorageError, get_storage_service

        try:
            return get_storage_service().generate_presigned_url(storage_path, expires_in=expires_in)
        except StorageError as exc:
            raise TrainingJobError(f"Failed to generate download URL: {exc}") from exc

    def get_training_logs(self, db: Session, job_id: str) -> str:
        job = self.get_job(db, job_id)
        if job is None:
            raise TrainingJobError("Training job not found.")
        return job.training_logs or ""

    # ----------------------------------------------------------------- helpers

    def _create_job_record(
        self,
        db: Session,
        *,
        version: DatasetVersion,
        model_name: str,
        fine_tune: FineTuneConfig,
        created_by: str | None = None,
        training_type: str = "fine_tune",
        cloud_provider_id: str | None = None,
        gpu_catalog_id: str | None = None,
        gpu_instance_id: str | None = None,
    ) -> TrainingJob:
        from backend.services.cloud_provider_service import CloudProviderService

        source_ids: list[str] = []
        if version.source_upload_ids_json:
            try:
                source_ids = json.loads(version.source_upload_ids_json)
            except json.JSONDecodeError:
                source_ids = []

        settings = get_settings()
        sequence = (db.scalar(select(func.count()).select_from(TrainingJob)) or 0) + 1
        public_job_id = f"training_job_{sequence:03d}"

        provider_name = None
        gpu_type = None
        estimated_cost = None
        total_epochs = fine_tune.epochs

        # Preferred path: an existing pool GPU was selected — derive provider/gpu
        # from the instance record and skip auto-provisioning entirely.
        if gpu_instance_id:
            from backend.models.gpu_instance import GpuInstanceRecord

            instance = db.get(GpuInstanceRecord, gpu_instance_id)
            if instance is not None:
                provider_name = instance.provider
                gpu_type = instance.gpu_type
                cloud_provider_id = cloud_provider_id or instance.provider_id
                gpu_catalog_id = gpu_catalog_id or instance.catalog_id
        elif cloud_provider_id and gpu_catalog_id:
            cloud_svc = CloudProviderService()
            provider_record = cloud_svc.get_provider_record(db, cloud_provider_id)
            catalog = cloud_svc.get_catalog_entry(db, gpu_catalog_id)
            if provider_record and catalog:
                provider_name = provider_record.provider_name
                gpu_type = catalog.gpu_name
                estimated_cost = cloud_svc.estimate_training_cost(
                    catalog, epochs=fine_tune.epochs
                )

        job = TrainingJob(
            job_id=public_job_id,
            dataset_count=version.train_count or version.total_records,
            dataset_version=version.version,
            dataset_version_id=version.id,
            status=TrainingJobStatus.CREATED,
            model_version=settings.model_version,
            model_name=model_name.strip(),
            training_type=training_type,
            created_by=created_by,
            progress=0.0,
            current_step=0,
            training_config_json=fine_tune.to_json(),
            dataset_ids_json=json.dumps(source_ids),
            cloud_provider_id=cloud_provider_id,
            gpu_catalog_id=gpu_catalog_id,
            gpu_instance_id=gpu_instance_id,
            provider=provider_name or settings.gpu_provider,
            gpu_type=gpu_type,
            estimated_cost_usd=estimated_cost,
            total_epochs=total_epochs,
        )
        self._append_log(
            job,
            f"Job queued (model={model_name}, dataset={version.version}, "
            f"provider={provider_name or settings.gpu_provider}, gpu={gpu_type or 'default'}, "
            f"epochs={fine_tune.epochs}, lora_rank={fine_tune.lora_rank}).",
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job

    @staticmethod
    def _validate_gpu_instance(db: Session, gpu_instance_id: str | None) -> None:
        """Ensure a selected pool GPU is usable before queuing training."""
        if not gpu_instance_id:
            return
        from backend.models.gpu_instance import (
            TERMINAL_GPU_STATUSES,
            GpuInstanceRecord,
            GpuInstanceStatus,
        )

        instance = db.get(GpuInstanceRecord, gpu_instance_id)
        if instance is None:
            raise TrainingJobError("Selected GPU instance was not found.")
        if instance.status in TERMINAL_GPU_STATUSES:
            raise TrainingJobError(
                f"Selected GPU is unavailable (status={instance.status.value})."
            )
        if instance.status in {GpuInstanceStatus.RUNNING, GpuInstanceStatus.TRAINING}:
            raise TrainingJobError("Selected GPU is busy running another workload.")

    def _has_active_job(self, db: Session) -> bool:
        count = (
            db.scalar(
                select(func.count())
                .select_from(TrainingJob)
                .where(TrainingJob.status.in_(tuple(ACTIVE_TRAINING_STATUSES)))
            )
            or 0
        )
        return count > 0

    @staticmethod
    def _dispatch_gpu_training(job_db_id: str) -> None:
        from backend.services.gpu_orchestrator import GpuOrchestratorService

        GpuOrchestratorService().dispatch_training(job_db_id)

    def _resolve_version(
        self,
        db: Session,
        dataset_version_id: str | None,
        dataset_version: str | None,
    ) -> DatasetVersion | None:
        if dataset_version_id:
            version = db.get(DatasetVersion, dataset_version_id)
            if version:
                return version
        if dataset_version:
            return db.scalar(
                select(DatasetVersion).where(DatasetVersion.version == dataset_version)
            )
        return None

    @staticmethod
    def _append_log(job: TrainingJob, message: str) -> None:
        timestamp = datetime.now(timezone.utc).isoformat()
        entry = f"[{timestamp}] {message}"
        job.training_logs = f"{job.training_logs}\n{entry}" if job.training_logs else entry
