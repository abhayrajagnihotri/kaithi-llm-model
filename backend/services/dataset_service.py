"""Dataset business logic — upload, listing, statistics."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.config.settings import get_settings
from backend.models.dataset import Dataset, DatasetStatus
from backend.services.storage import FOLDER_UPLOADS, StorageError, public_storage_reference, upload_file
from backend.services.validation import normalize_content_type, validate_upload_request
from backend.workers.dataset_tasks import process_dataset_task

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UploadResult:
    success: bool
    dataset_id: str | None
    status: str | None
    file_url: str | None
    message: str
    error: str | None = None


@dataclass(frozen=True)
class DatasetStatistics:
    total_uploaded: int
    processing: int
    ready_for_training: int
    failed: int
    used_for_training: int


class DatasetService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._settings = get_settings()

    async def upload_dataset(
        self,
        *,
        user_id: str,
        file: UploadFile,
        language: str = "kaithi",
        kaithi_text: str | None = None,
        hindi_text: str | None = None,
        content_length: int | None = None,
    ) -> UploadResult:
        hindi = (hindi_text or "").strip()
        if not hindi:
            return UploadResult(
                success=False,
                dataset_id=None,
                status=None,
                file_url=None,
                message="Upload failed",
                error="Hindi translation is required.",
            )

        optional_kaithi = (kaithi_text or "").strip()

        filename = file.filename or "upload.bin"
        content_type = normalize_content_type(file.content_type, filename)
        data = await file.read()

        if content_length is not None and content_length > self._settings.max_upload_bytes:
            return UploadResult(
                success=False,
                dataset_id=None,
                status=None,
                file_url=None,
                message="Upload failed",
                error=f"Content-Length exceeds {self._settings.max_upload_size_mb} MB limit.",
            )

        upload_check = validate_upload_request(
            filename=filename,
            content_type=content_type,
            data=data,
            max_bytes=self._settings.max_upload_bytes,
        )
        if not upload_check.valid:
            return UploadResult(
                success=False,
                dataset_id=None,
                status=None,
                file_url=None,
                message="Upload failed",
                error=upload_check.error,
            )

        try:
            file_url, file_path, storage_provider = upload_file(
                data=data,
                filename=filename,
                content_type=content_type,
                folder=FOLDER_UPLOADS,
            )
        except StorageError as exc:
            logger.error("Storage upload failed: %s", exc)
            return UploadResult(
                success=False,
                dataset_id=None,
                status=None,
                file_url=None,
                message="Upload failed",
                error=str(exc),
            )

        dataset = Dataset(
            user_id=user_id,
            file_name=filename,
            file_path=file_path,
            file_url=file_url,
            file_type=content_type,
            file_size=len(data),
            storage_provider=storage_provider,
            language=language,
            status=DatasetStatus.UPLOADED,
            metadata_json=json.dumps(
                {
                    "kaithi_text": optional_kaithi or None,
                    "hindi_text": hindi,
                },
                ensure_ascii=False,
            ),
        )
        self._db.add(dataset)
        self._db.commit()
        self._db.refresh(dataset)

        try:
            process_dataset_task.delay(dataset.id)
        except Exception as exc:
            logger.warning("Celery unavailable (%s) — running validation synchronously.", exc)
            process_dataset_task(dataset.id)

        logger.info("Dataset %s uploaded by user %s — validation queued", dataset.id, user_id)

        return UploadResult(
            success=True,
            dataset_id=dataset.id,
            status=DatasetStatus.UPLOADED.value,
            file_url=public_storage_reference(
                file_path=file_path,
                file_url=file_url,
                storage_provider=storage_provider,
            ),
            message="Upload successful. Validation started.",
        )

    def list_user_datasets(self, user_id: str) -> list[Dataset]:
        return list(
            self._db.scalars(
                select(Dataset)
                .where(Dataset.user_id == user_id)
                .order_by(Dataset.created_at.desc())
            )
        )

    def get_dataset(self, dataset_id: str, user_id: str) -> Dataset | None:
        return self._db.scalar(
            select(Dataset).where(Dataset.id == dataset_id, Dataset.user_id == user_id)
        )

    def list_exportable_datasets(self) -> list[Dataset]:
        return list(
            self._db.scalars(
                select(Dataset)
                .where(
                    Dataset.status.in_(
                        [DatasetStatus.READY_FOR_TRAINING, DatasetStatus.USED_FOR_TRAINING]
                    )
                )
                .order_by(Dataset.created_at.desc())
            )
        )

    def get_export_statistics(self) -> dict[str, int]:
        datasets = self.list_exportable_datasets()
        image_count = sum(1 for d in datasets if d.file_type.startswith("image/"))
        text_count = len(datasets) - image_count
        return {
            "total_ready": len(datasets),
            "total_images": image_count,
            "total_text_files": text_count,
        }

    def get_statistics(self, user_id: str | None = None) -> DatasetStatistics:
        query = select(Dataset.status, func.count()).group_by(Dataset.status)
        if user_id:
            query = select(Dataset.status, func.count()).where(Dataset.user_id == user_id).group_by(Dataset.status)

        counts = {status: count for status, count in self._db.execute(query).all()}

        uploaded = counts.get(DatasetStatus.UPLOADED, 0)
        processing = counts.get(DatasetStatus.PROCESSING, 0)
        ready = counts.get(DatasetStatus.READY_FOR_TRAINING, 0)
        failed = counts.get(DatasetStatus.FAILED, 0)
        used = counts.get(DatasetStatus.USED_FOR_TRAINING, 0)

        return DatasetStatistics(
            total_uploaded=uploaded + processing + ready + failed + used,
            processing=uploaded + processing,
            ready_for_training=ready,
            failed=failed,
            used_for_training=used,
        )
