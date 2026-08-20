"""Background dataset validation and processing tasks.

Worker flow:
    DB lookup -> mark PROCESSING -> download from storage -> file validation
    -> per-record pipeline (via DatasetProcessor) -> upload processed dataset
    -> update DB status. Includes retry handling, structured logging, and
    failure tracking.
"""

from __future__ import annotations

import logging

from sqlalchemy import select

from backend.models.database import SessionLocal
from backend.models.dataset import Dataset, DatasetStatus, ProcessingStatus, UploadStatus
from backend.services.processor import DatasetProcessor
from backend.services.storage import StorageError, get_storage_service
from backend.services.upload_scoring import UploadScoringService
from backend.services.validation import validate_dataset_file
from backend.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
RETRY_COUNTDOWN_SECONDS = 30


@celery_app.task(name="datasets.process_dataset", bind=True, max_retries=MAX_RETRIES)
def process_dataset_task(self, dataset_id: str) -> dict:
    """Validate, process, and promote a dataset after upload."""
    attempt = self.request.retries + 1
    logger.info("[dataset=%s] processing started (attempt %d/%d)", dataset_id, attempt, MAX_RETRIES + 1)

    db = SessionLocal()
    processor = DatasetProcessor()

    try:
        dataset = db.get(Dataset, dataset_id)
        if dataset is None:
            logger.error("[dataset=%s] not found — aborting", dataset_id)
            return {"success": False, "error": "Dataset not found"}

        dataset.status = DatasetStatus.PROCESSING
        dataset.processing_status = ProcessingStatus.PROCESSING.value
        dataset.upload_status = UploadStatus.PENDING.value
        dataset.score = None
        db.commit()

        storage = get_storage_service()
        if not storage.exists(dataset.file_path):
            logger.warning("[dataset=%s] file missing in storage: %s", dataset_id, dataset.file_path)
            processor.mark_failed(
                db,
                dataset,
                error_message="Uploaded file not found in storage.",
            )
            return {"success": False, "dataset_id": dataset_id, "error": "File not found", "score": 0.0}

        try:
            data = storage.download(dataset.file_path)
        except StorageError as exc:
            logger.error("[dataset=%s] storage download failed: %s", dataset_id, exc)
            processor.mark_failed(db, dataset, error_message=str(exc))
            return {"success": False, "dataset_id": dataset_id, "error": str(exc), "score": 0.0}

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
            logger.info(
                "[dataset=%s] file validation failed: %s",
                dataset_id,
                "; ".join(validation.errors),
            )
            processor.mark_failed(
                db,
                dataset,
                error_message="; ".join(validation.errors),
            )
            return {
                "success": False,
                "dataset_id": dataset_id,
                "errors": list(validation.errors),
                "score": 0.0,
            }

        result = processor.process(db, dataset)
        if not result.success:
            logger.info("[dataset=%s] pipeline rejected: %s", dataset_id, result.error_message)
            processor.mark_failed(
                db,
                dataset,
                error_message=result.error_message or "Processing failed",
            )
            return {
                "success": False,
                "dataset_id": dataset_id,
                "error": result.error_message,
                "score": 0.0,
            }

        logger.info(
            "[dataset=%s] processing complete → READY_FOR_TRAINING (score=%.2f)",
            dataset_id,
            dataset.score or 0.0,
        )
        return {
            "success": True,
            "dataset_id": dataset_id,
            "status": DatasetStatus.READY_FOR_TRAINING.value,
            "upload_status": dataset.upload_status,
            "score": dataset.score,
            "quality_score": dataset.quality_score,
        }
    except Exception as exc:
        logger.exception("[dataset=%s] task error on attempt %d: %s", dataset_id, attempt, exc)
        db.rollback()
        dataset = db.get(Dataset, dataset_id)
        if dataset:
            processor.mark_failed(
                db,
                dataset,
                error_message=f"Processing error (attempt {attempt}): {exc}",
            )
        if self.request.retries < MAX_RETRIES:
            is_ocr_failure = "OCR" in str(exc) or "ocr" in str(exc).lower()
            countdown = RETRY_COUNTDOWN_SECONDS * (2 if is_ocr_failure else 1)
            logger.info("[dataset=%s] retrying in %ds (ocr=%s)", dataset_id, countdown, is_ocr_failure)
            raise self.retry(exc=exc, countdown=countdown) from exc
        logger.error("[dataset=%s] exhausted retries — permanent failure", dataset_id)
        return {"success": False, "dataset_id": dataset_id, "error": str(exc), "score": 0.0}
    finally:
        db.close()
