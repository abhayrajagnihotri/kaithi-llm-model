"""Dataset business logic — upload, listing, statistics."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from datetime import datetime, timezone

from backend.config.settings import get_settings
from backend.models.dataset import Dataset, DatasetStatus, ProcessingStatus, UploadStatus
from backend.services.pipeline import INSTRUCTION, generate_dataset
from backend.services.storage import (
    FOLDER_UPLOADS,
    StorageError,
    get_storage_service,
    public_storage_reference,
    upload_file,
)
from backend.services.upload_validation import (
    UploadMode,
    UploadSource,
    parse_upload_mode,
    validate_upload_inputs,
)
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
        file: UploadFile | None = None,
        hindi_file: UploadFile | None = None,
        language: str = "kaithi",
        upload_mode: str = UploadMode.SEPARATE.value,
        kaithi_text: str | None = None,
        hindi_text: str | None = None,
        content_length: int | None = None,
    ) -> UploadResult:
        mode = parse_upload_mode(upload_mode)
        input_check = validate_upload_inputs(
            mode,
            file=file,
            hindi_file=hindi_file,
            kaithi_text=kaithi_text,
            hindi_text=hindi_text,
        )
        if not input_check.valid:
            return UploadResult(
                success=False,
                dataset_id=None,
                status=None,
                file_url=None,
                message="Upload failed",
                error=input_check.error,
            )

        kaithi = (kaithi_text or "").strip()
        hindi = (hindi_text or "").strip()
        hindi_file_name: str | None = None

        if hindi_file and (hindi_file.filename or "").strip():
            hindi_bytes = await hindi_file.read()
            hindi_from_file, hindi_file_name, read_error = self._read_text_upload(
                hindi_bytes,
                hindi_file.filename or "hindi.txt",
            )
            if read_error:
                return UploadResult(
                    success=False,
                    dataset_id=None,
                    status=None,
                    file_url=None,
                    message="Upload failed",
                    error=read_error,
                )
            hindi = hindi or hindi_from_file

        prepared = await self._prepare_primary_file(
            mode=mode,
            file=file,
            kaithi_text=kaithi,
            hindi_text=hindi,
        )
        if isinstance(prepared, UploadResult):
            return prepared

        filename, content_type, data = prepared
        upload_source = (
            UploadSource.COMBINED_KAITHI_HINDI
            if mode is UploadMode.COMBINED
            else UploadSource.SEPARATE_KAITHI_HINDI
        )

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
            upload_mode=mode.value,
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
            upload_status=UploadStatus.PENDING.value,
            score=None,
            metadata_json=json.dumps(
                {
                    "upload_mode": mode.value,
                    "upload_source": upload_source.value,
                    "kaithi_text": kaithi or None,
                    "hindi_text": hindi or None,
                    "hindi_file_name": hindi_file_name,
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

    def get_processing_queue(self) -> dict[str, int]:
        """Admin dashboard — counts grouped by pipeline processing_status."""
        rows = self._db.execute(
            select(Dataset.processing_status, func.count()).group_by(Dataset.processing_status)
        ).all()
        counts = {status: count for status, count in rows}
        return {
            "pending": counts.get(ProcessingStatus.PENDING.value, 0),
            "processing": counts.get(ProcessingStatus.PROCESSING.value, 0),
            "completed": counts.get(ProcessingStatus.COMPLETED.value, 0),
            "failed": counts.get(ProcessingStatus.FAILED.value, 0),
        }

    def get_processing_statistics(self) -> dict[str, float | int]:
        """Admin dashboard — aggregated record-level pipeline statistics."""
        datasets = list(self._db.scalars(select(Dataset)))
        total_records = valid_records = rejected_records = duplicate_records = 0
        score_sum = 0.0
        score_count = 0

        for dataset in datasets:
            report = self._read_pipeline_report(dataset)
            if report:
                total_records += int(report.get("total_records", 0))
                valid_records += int(report.get("valid_records", 0))
                rejected_records += int(report.get("rejected_records", 0))
                duplicate_records += int(report.get("duplicate_records", 0))
            if dataset.quality_score is not None:
                score_sum += dataset.quality_score
                score_count += 1

        return {
            "total_datasets": len(datasets),
            "total_records": total_records,
            "valid_records": valid_records,
            "rejected_records": rejected_records,
            "duplicate_records": duplicate_records,
            "average_quality_score": round(score_sum / score_count, 2) if score_count else 0.0,
        }

    def collect_approved_pairs(self) -> tuple[list[dict], list[str]]:
        """Download approved datasets and collect valid training pairs.

        Returns ``(pairs, source_dataset_ids)`` where source ids are the
        datasets that contributed at least one valid pair.
        """
        storage = get_storage_service()
        pairs: list[dict] = []
        source_ids: list[str] = []
        exportable = self.list_exportable_datasets()
        logger.info("Collecting training pairs from %d exportable upload(s)", len(exportable))

        for dataset in exportable:
            try:
                raw = storage.download(dataset.file_path)
            except StorageError as exc:
                logger.warning("Skipping dataset %s during collection: %s", dataset.id, exc)
                continue
            contributed = False
            for line in raw.decode("utf-8", errors="replace").splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    record = json.loads(stripped)
                except json.JSONDecodeError:
                    continue
                if isinstance(record, dict) and record.get("input") and record.get("output"):
                    pairs.append(
                        {
                            "instruction": record.get("instruction") or INSTRUCTION,
                            "input": record["input"],
                            "output": record["output"],
                        }
                    )
                    contributed = True
            if contributed:
                source_ids.append(dataset.id)

        logger.info(
            "Collected %d training pair(s) from %d/%d exportable upload(s)",
            len(pairs),
            len(source_ids),
            len(exportable),
        )
        return pairs, source_ids

    def aggregate_source_stats(self, source_ids: list[str]) -> dict[str, float | int]:
        """Aggregate pipeline record stats across the given source datasets."""
        if not source_ids:
            return {
                "total_records": 0,
                "valid_records": 0,
                "rejected_records": 0,
                "duplicate_records": 0,
                "quality_score": 0.0,
            }
        datasets = list(self._db.scalars(select(Dataset).where(Dataset.id.in_(source_ids))))
        total = valid = rejected = duplicate = 0
        score_sum = 0.0
        score_count = 0
        for dataset in datasets:
            report = self._read_pipeline_report(dataset)
            if report:
                total += int(report.get("total_records", 0))
                valid += int(report.get("valid_records", 0))
                rejected += int(report.get("rejected_records", 0))
                duplicate += int(report.get("duplicate_records", 0))
            if dataset.quality_score is not None:
                score_sum += dataset.quality_score
                score_count += 1
        return {
            "total_records": total,
            "valid_records": valid,
            "rejected_records": rejected,
            "duplicate_records": duplicate,
            "quality_score": round(score_sum / score_count, 2) if score_count else 0.0,
        }

    def generate_training_dataset(self, version: str | None = None):
        """Consolidate approved datasets into train/validation/test splits.

        Downloads each training-ready JSONL, collects valid pairs, and writes
        80/10/10 splits to object storage under ``processed/datasets/``.
        """
        pairs, _ = self.collect_approved_pairs()
        if not pairs:
            raise ValueError("No approved training pairs available to generate a dataset.")

        version = version or datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        return generate_dataset(pairs, version=version, storage=get_storage_service())

    @staticmethod
    def _read_pipeline_report(dataset: Dataset) -> dict | None:
        if not dataset.metadata_json:
            return None
        try:
            payload = json.loads(dataset.metadata_json)
        except json.JSONDecodeError:
            return None
        if isinstance(payload, dict):
            report = payload.get("pipeline_report")
            return report if isinstance(report, dict) else None
        return None

    @staticmethod
    def _read_text_upload(
        data: bytes,
        filename: str,
    ) -> tuple[str, str, str | None]:
        if not data:
            return "", filename, "Hindi file is empty."
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            return "", filename, "Hindi file must be valid UTF-8."
        stripped = text.strip()
        if not stripped:
            return "", filename, "Hindi file is empty."
        return stripped, filename, None

    async def _prepare_primary_file(
        self,
        *,
        mode: UploadMode,
        file: UploadFile | None,
        kaithi_text: str,
        hindi_text: str,
    ) -> tuple[str, str, bytes] | UploadResult:
        if file and (file.filename or "").strip():
            filename = file.filename or "upload.bin"
            content_type = normalize_content_type(file.content_type, filename)
            data = await file.read()
            return filename, content_type, data

        if mode is UploadMode.COMBINED:
            return UploadResult(
                success=False,
                dataset_id=None,
                status=None,
                file_url=None,
                message="Upload failed",
                error="Upload a combined Kaithi + Hindi file.",
            )

        record: dict[str, str] = {}
        if kaithi_text:
            record["kaithi_text"] = kaithi_text
        if hindi_text:
            record["hindi"] = hindi_text
        data = json.dumps(record, ensure_ascii=False).encode("utf-8")
        return "kaithi-hindi-pair.json", "application/json", data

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
