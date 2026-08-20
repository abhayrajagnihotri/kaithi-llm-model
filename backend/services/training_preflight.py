"""Pre-flight validation before dispatching a training job."""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy.orm import Session

from backend.gpu.services.bootstrap_service import GpuBootstrapService
from backend.models.cloud_provider import CloudProvider
from backend.models.dataset_version import DatasetVersion, DatasetVersionStatus
from backend.models.gpu_instance import (
    GpuBootstrapStatus,
    GpuInstanceRecord,
    GpuInstanceStatus,
    TERMINAL_GPU_STATUSES,
)
from backend.services.storage import StorageError, check_storage_connection
from backend.services.training_job_service import TrainingJobError

logger = logging.getLogger(__name__)


class TrainingPreflightService:
    """Validate dataset, GPU pool instance, and storage before training."""

    def validate_start(
        self,
        db: Session,
        *,
        version: DatasetVersion,
        gpu_instance_id: str | None,
        created_by: str | None = None,
    ) -> dict[str, Any]:
        self._validate_dataset_version(version)
        if gpu_instance_id:
            self._validate_gpu_instance(db, gpu_instance_id)
        self._validate_storage()
        logger.info(
            json.dumps(
                {
                    "event": "training_preflight",
                    "status": "passed",
                    "dataset_version": version.version,
                    "gpu_instance_id": gpu_instance_id,
                    "created_by": created_by,
                }
            )
        )
        return {"ok": True}

    @staticmethod
    def _validate_dataset_version(version: DatasetVersion) -> None:
        if version.status != DatasetVersionStatus.READY:
            raise TrainingJobError(
                f"Dataset version '{version.version}' is not ready (status={version.status.value})."
            )
        if not version.train_path or not version.validation_path:
            raise TrainingJobError(
                f"Dataset version '{version.version}' is missing train or validation paths in storage."
            )
        if (version.train_count or 0) < 1:
            raise TrainingJobError(
                f"Dataset version '{version.version}' has no training records."
            )

    @staticmethod
    def _validate_gpu_instance(db: Session, gpu_instance_id: str) -> None:
        instance = db.get(GpuInstanceRecord, gpu_instance_id)
        if instance is None:
            raise TrainingJobError("Selected GPU instance was not found.")

        if instance.status in TERMINAL_GPU_STATUSES:
            raise TrainingJobError(
                f"Selected GPU is unavailable (status={instance.status.value})."
            )

        if instance.status in {GpuInstanceStatus.RUNNING, GpuInstanceStatus.TRAINING}:
            if instance.training_job_id:
                raise TrainingJobError("Selected GPU is busy running another training job.")

        if instance.bootstrap_status != GpuBootstrapStatus.READY:
            raise TrainingJobError(
                "Selected GPU is not ready for training. "
                "Wait for bootstrap to complete or pick another GPU."
            )

        if instance.status not in {
            GpuInstanceStatus.READY,
            GpuInstanceStatus.STOPPED,
            GpuInstanceStatus.RUNNING,
        }:
            raise TrainingJobError(
                f"Selected GPU cannot accept training (status={instance.status.value})."
            )

        if not instance.ip_address and instance.provider != "local":
            raise TrainingJobError("Selected GPU has no reachable IP address yet.")

        provider = db.get(CloudProvider, instance.provider_id) if instance.provider_id else None
        if instance.provider != "local" and provider is None:
            raise TrainingJobError(
                f"Cloud provider configuration missing for GPU provider '{instance.provider}'."
            )

        if instance.provider != "local":
            health = GpuBootstrapService().health_check(db, instance.id)
            if health.get("status") != "healthy":
                raise TrainingJobError(
                    "Selected GPU failed health check. Run health check on the GPU pool page."
                )

    @staticmethod
    def _validate_storage() -> None:
        try:
            check_storage_connection()
        except StorageError as exc:
            raise TrainingJobError(f"Object storage is not accessible: {exc}") from exc


def training_display_status(status_value: str) -> str:
    """Map persisted status to user-facing pipeline labels."""
    mapping = {
        "CREATED": "QUEUED",
        "PROVISIONING_GPU": "ALLOCATING_GPU",
        "CONFIGURING_ENVIRONMENT": "ALLOCATING_GPU",
        "DATASET_PREPARATION": "PREPARING_DATA",
        "LOADING_MODEL": "PREPARING_DATA",
        "STARTING_TRAINING": "TRAINING",
        "TRAINING_RUNNING": "TRAINING",
        "EVALUATION": "VALIDATING",
        "UPLOADING_MODEL": "UPLOADING_MODEL",
        "COMPLETED": "COMPLETED",
        "FAILED": "FAILED",
        "CANCELLED": "CANCELLED",
        "PAUSED": "TRAINING",
        "CLEANING_RESOURCE": "UPLOADING_MODEL",
    }
    return mapping.get(status_value, status_value)
