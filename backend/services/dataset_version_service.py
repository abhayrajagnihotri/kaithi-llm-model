"""Dataset version management — create, list, promote, and delete versioned,
training-ready dataset snapshots stored in DigitalOcean Spaces.
"""

from __future__ import annotations

import json
import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models.dataset_version import DatasetVersion, DatasetVersionStatus
from backend.services.dataset_service import DatasetService
from backend.services.pipeline import generate_dataset
from backend.services.storage import (
    FOLDER_PROCESSED_DATASETS,
    S3ObjectStorageService,
    StorageError,
    get_storage_service,
)

logger = logging.getLogger(__name__)


class DatasetVersionError(Exception):
    """Raised when a dataset version operation cannot be completed."""


class DatasetVersionService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._datasets = DatasetService(db)

    # ------------------------------------------------------------------ create

    def create_version(
        self,
        *,
        name: str,
        description: str | None = None,
        version: str | None = None,
        created_by: str | None = None,
    ) -> DatasetVersion:
        """Build a new immutable dataset version from approved uploads.

        Collects approved training pairs, writes 80/10/10 splits to a
        version-scoped folder in object storage, and persists metadata. Never
        overwrites an existing version.
        """
        label = (version or "").strip() or self._next_version_label()
        if self._get_by_label(label) is not None:
            raise DatasetVersionError(f"Dataset version '{label}' already exists.")

        exportable = self._datasets.list_exportable_datasets()
        logger.info(
            "Building dataset version %s from %d training-ready upload(s)",
            label,
            len(exportable),
        )

        pairs, source_ids = self._datasets.collect_approved_pairs()
        if not pairs:
            logger.warning(
                "No training pairs found among %d READY_FOR_TRAINING upload(s)",
                len(exportable),
            )
            raise DatasetVersionError("No approved training pairs available to build a version.")

        logger.info(
            "Collected %d training pair(s) from %d upload(s) for version %s",
            len(pairs),
            len(source_ids),
            label,
        )

        try:
            generated = generate_dataset(pairs, version=label, storage=get_storage_service())
        except StorageError as exc:
            logger.error("S3 upload failed for dataset version %s: %s", label, exc)
            raise DatasetVersionError(f"Failed to upload dataset splits: {exc}") from exc
        except ValueError as exc:
            logger.error("Dataset generation failed for version %s: %s", label, exc)
            raise DatasetVersionError(str(exc)) from exc

        stats = self._datasets.aggregate_source_stats(source_ids)

        record = DatasetVersion(
            name=name.strip() or label,
            description=(description or "").strip() or None,
            version=label,
            status=DatasetVersionStatus.DRAFT,
            source_upload_ids_json=json.dumps(source_ids),
            total_records=stats["total_records"] or generated.train_count
            + generated.validation_count
            + generated.test_count,
            valid_records=stats["valid_records"] or len(pairs),
            rejected_records=stats["rejected_records"],
            duplicate_records=stats["duplicate_records"],
            quality_score=stats["quality_score"],
            storage_path=f"{FOLDER_PROCESSED_DATASETS}/{label}",
            train_path=generated.train_path,
            validation_path=generated.validation_path,
            test_path=generated.test_path,
            train_count=generated.train_count,
            validation_count=generated.validation_count,
            test_count=generated.test_count,
            created_by=created_by,
        )
        self._db.add(record)
        try:
            self._db.commit()
        except Exception as exc:
            self._db.rollback()
            logger.error("Database commit failed for dataset version %s: %s", label, exc)
            raise DatasetVersionError("Failed to save dataset version.") from exc
        self._db.refresh(record)
        logger.info(
            "Created dataset version %s (pairs=%d train=%d val=%d test=%d storage=%s)",
            label,
            len(pairs),
            generated.train_count,
            generated.validation_count,
            generated.test_count,
            record.storage_path,
        )
        return record

    # -------------------------------------------------------------------- read

    def list_versions(self) -> list[DatasetVersion]:
        return list(
            self._db.scalars(select(DatasetVersion).order_by(DatasetVersion.created_at.desc()))
        )

    def get_version(self, version_id: str) -> DatasetVersion | None:
        return self._db.get(DatasetVersion, version_id) or self._get_by_label(version_id)

    def get_statistics(self) -> dict[str, float | int]:
        versions = self.list_versions()
        ready = sum(1 for v in versions if v.status == DatasetVersionStatus.READY)
        draft = sum(1 for v in versions if v.status == DatasetVersionStatus.DRAFT)
        scores = [v.quality_score for v in versions if v.quality_score is not None]
        return {
            "total_versions": len(versions),
            "ready_versions": ready,
            "draft_versions": draft,
            "average_quality_score": round(sum(scores) / len(scores), 2) if scores else 0.0,
        }

    def download_links(self, version: DatasetVersion) -> dict[str, str | None]:
        """Return client-safe download references for each split.

        For Spaces, short-lived presigned URLs are returned (no credentials
        exposed). For local storage, the file reference is returned.
        """
        storage = get_storage_service()
        links: dict[str, str | None] = {}
        for split, path in (
            ("train", version.train_path),
            ("validation", version.validation_path),
            ("test", version.test_path),
        ):
            if not path:
                links[split] = None
            elif isinstance(storage, S3ObjectStorageService):
                try:
                    links[split] = storage.generate_presigned_url(path, expires_in=3600)
                except StorageError as exc:
                    logger.warning("Presign failed for %s: %s", path, exc)
                    links[split] = None
            else:
                links[split] = storage.get_file_url(path)
        return links

    # ------------------------------------------------------------------ update

    def mark_ready(self, version_id: str) -> DatasetVersion:
        version = self.get_version(version_id)
        if version is None:
            raise DatasetVersionError("Dataset version not found.")
        version.status = DatasetVersionStatus.READY
        self._db.commit()
        self._db.refresh(version)
        logger.info("Dataset version %s marked READY", version.version)
        return version

    def delete_version(self, version_id: str) -> bool:
        version = self.get_version(version_id)
        if version is None:
            return False
        storage = get_storage_service()
        for path in (version.train_path, version.validation_path, version.test_path):
            if not path:
                continue
            try:
                storage.delete(path)
            except StorageError as exc:
                logger.warning("Could not delete %s: %s", path, exc)
        self._db.delete(version)
        self._db.commit()
        logger.info("Deleted dataset version %s", version.version)
        return True

    # ----------------------------------------------------------------- helpers

    def _get_by_label(self, label: str) -> DatasetVersion | None:
        return self._db.scalar(select(DatasetVersion).where(DatasetVersion.version == label))

    def _next_version_label(self) -> str:
        count = self._db.scalar(select(func.count()).select_from(DatasetVersion)) or 0
        return f"v{count + 1}.0"
