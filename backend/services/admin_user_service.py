"""Admin user activity queries — datasets and training jobs by user."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models.dataset import Dataset
from backend.models.training_job import TrainingJob
from backend.services.dataset_service import DatasetService


@dataclass(frozen=True)
class UserUploadSummary:
    id: str
    file_name: str
    upload_date: datetime
    status: str
    processing_status: str | None


@dataclass(frozen=True)
class UserActivitySummary:
    total_uploads: int
    processing: int
    ready_for_training: int
    failed: int
    used_for_training: int
    training_jobs_created: int
    last_activity: datetime | None
    uploads: list[UserUploadSummary]


class AdminUserService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._dataset_service = DatasetService(db)

    def get_user_activity(self, user_id: str) -> UserActivitySummary:
        datasets = self._dataset_service.list_user_datasets(user_id)
        stats = self._dataset_service.get_statistics(user_id)

        training_jobs_created = self._db.scalar(
            select(func.count())
            .select_from(TrainingJob)
            .where(TrainingJob.created_by == user_id)
        ) or 0

        last_activity: datetime | None = None
        if datasets:
            last_activity = max(d.updated_at for d in datasets)

        uploads = [
            UserUploadSummary(
                id=dataset.id,
                file_name=dataset.file_name,
                upload_date=dataset.created_at,
                status=dataset.status.value,
                processing_status=dataset.processing_status,
            )
            for dataset in datasets
        ]

        return UserActivitySummary(
            total_uploads=stats.total_uploaded,
            processing=stats.processing,
            ready_for_training=stats.ready_for_training,
            failed=stats.failed,
            used_for_training=stats.used_for_training,
            training_jobs_created=training_jobs_created,
            last_activity=last_activity,
            uploads=uploads,
        )
