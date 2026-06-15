"""Background dataset validation and processing tasks."""

from __future__ import annotations

import logging

from sqlalchemy import select

from backend.models.database import SessionLocal
from backend.models.dataset import Dataset, DatasetStatus
from backend.services.processor import DatasetProcessor
from backend.services.storage import StorageError, get_storage_service
from backend.services.training_monitor import TrainingMonitorService
from backend.services.validation import validate_dataset_file
from backend.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="datasets.process_dataset", bind=True, max_retries=3)
def process_dataset_task(self, dataset_id: str) -> dict:
    """Validate, process, and promote a dataset after upload."""
    db = SessionLocal()
    processor = DatasetProcessor()
    monitor = TrainingMonitorService()

    try:
        dataset = db.get(Dataset, dataset_id)
        if dataset is None:
            return {"success": False, "error": "Dataset not found"}

        dataset.status = DatasetStatus.PROCESSING
        db.commit()

        storage = get_storage_service()
        if not storage.exists(dataset.file_path):
            processor.mark_failed(
                db,
                dataset,
                validation_score=0.0,
                error_message="Uploaded file not found in storage.",
            )
            return {"success": False, "dataset_id": dataset_id, "error": "File not found"}

        try:
            data = storage.download(dataset.file_path)
        except StorageError as exc:
            processor.mark_failed(
                db,
                dataset,
                validation_score=0.0,
                error_message=str(exc),
            )
            return {"success": False, "dataset_id": dataset_id, "error": str(exc)}

        existing_hashes = {
            row
            for row in db.scalars(
                select(Dataset.content_hash).where(
                    Dataset.content_hash.is_not(None),
                    Dataset.id != dataset.id,
                )
            )
            if row
        }

        validation = validate_dataset_file(
            data=data,
            filename=dataset.file_name,
            content_type=dataset.file_type,
            existing_hashes=existing_hashes,
        )
        dataset.content_hash = validation.content_hash

        if not validation.passed:
            processor.mark_failed(
                db,
                dataset,
                validation_score=validation.score,
                error_message="; ".join(validation.errors),
            )
            return {"success": False, "dataset_id": dataset_id, "errors": validation.errors}

        result = processor.process(db, dataset, validation_score=validation.score)
        if not result.success:
            processor.mark_failed(
                db,
                dataset,
                validation_score=validation.score,
                error_message=result.error_message or "Processing failed",
            )
            return {"success": False, "dataset_id": dataset_id, "error": result.error_message}

        job = monitor.evaluate(db)
        return {
            "success": True,
            "dataset_id": dataset_id,
            "status": DatasetStatus.READY_FOR_TRAINING.value,
            "training_job_id": job.id if job else None,
        }
    except Exception as exc:
        logger.exception("Dataset task failed for %s", dataset_id)
        db.rollback()
        dataset = db.get(Dataset, dataset_id)
        if dataset:
            dataset.status = DatasetStatus.FAILED
            dataset.error_message = str(exc)
            db.commit()
        raise self.retry(exc=exc, countdown=30) from exc
    finally:
        db.close()
