"""Celery task — download HuggingFace base models in background."""

from __future__ import annotations

import logging

from backend.models.database import SessionLocal
from backend.services.model_download_service import ModelDownloadService
from backend.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="models.download_base_model", bind=True, max_retries=2)
def download_base_model_task(self, record_id: str) -> dict:
    db = SessionLocal()
    try:
        service = ModelDownloadService()
        record = service.download_and_verify(db, record_id)
        return {"success": True, "model_id": record.id, "status": record.status.value}
    except Exception as exc:
        logger.exception("Base model download task failed for %s", record_id)
        raise self.retry(exc=exc, countdown=60) from exc
    finally:
        db.close()
