"""HuggingFace base model download and verification."""

from __future__ import annotations

import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config.settings import get_settings
from backend.config.storage_paths import get_storage_paths
from backend.models.base_model import BaseModelRecord, BaseModelStatus
from backend.services.storage import get_storage_service, upload_directory

logger = logging.getLogger(__name__)

# Supported base models for Kaithi fine-tuning
SUPPORTED_BASE_MODELS: dict[str, str] = {
    "llama-3.1-8b": "meta-llama/Meta-Llama-3.1-8B-Instruct",
    "llama-3.1-8b-base": "meta-llama/Meta-Llama-3.1-8B",
    "tinyllama": "TinyLlama/TinyLlama-1.1B-Chat-v1.0",
}


class ModelDownloadError(Exception):
    """Raised when model download or verification fails."""


class ModelDownloadService:
    def list_base_models(self, db: Session) -> list[BaseModelRecord]:
        return list(db.scalars(select(BaseModelRecord).order_by(BaseModelRecord.created_at.desc())))

    def get_base_model(self, db: Session, model_id: str) -> BaseModelRecord | None:
        return db.get(BaseModelRecord, model_id)

    def resolve_huggingface_id(self, base_model_key: str) -> str:
        key = base_model_key.strip().lower()
        if key in SUPPORTED_BASE_MODELS:
            return SUPPORTED_BASE_MODELS[key]
        if "/" in base_model_key:
            return base_model_key
        raise ModelDownloadError(
            f"Unknown base model '{base_model_key}'. Supported: {', '.join(SUPPORTED_BASE_MODELS)}"
        )

    def queue_download(
        self,
        db: Session,
        *,
        name: str,
        base_model: str,
        version: str = "1.0.0",
    ) -> BaseModelRecord:
        hf_id = self.resolve_huggingface_id(base_model)
        existing = db.scalar(select(BaseModelRecord).where(BaseModelRecord.name == name.strip()))
        if existing and existing.status == BaseModelStatus.READY:
            raise ModelDownloadError(f"Base model '{name}' is already downloaded and verified.")

        if existing:
            record = existing
            record.status = BaseModelStatus.PENDING
            record.download_progress = 0.0
            record.error_message = None
        else:
            record = BaseModelRecord(
                name=name.strip(),
                huggingface_id=hf_id,
                version=version,
                status=BaseModelStatus.PENDING,
            )
            db.add(record)

        db.commit()
        db.refresh(record)

        from backend.workers.model_download_tasks import download_base_model_task

        download_base_model_task.delay(record.id)
        return record

    def download_and_verify(self, db: Session, record_id: str) -> BaseModelRecord:
        record = db.get(BaseModelRecord, record_id)
        if record is None:
            raise ModelDownloadError("Base model record not found.")

        settings = get_settings()
        paths = get_storage_paths()
        local_root = Path(settings.model_cache_root) / "base_models" / record.name
        local_root.mkdir(parents=True, exist_ok=True)

        record.status = BaseModelStatus.DOWNLOADING
        record.local_path = str(local_root)
        db.commit()

        try:
            token = settings.resolved_huggingface_token or None
            from huggingface_hub import snapshot_download

            snapshot_download(
                repo_id=record.huggingface_id,
                local_dir=str(local_root),
                token=token,
                resume_download=True,
            )
            record.download_progress = 90.0
            record.status = BaseModelStatus.VERIFYING
            db.commit()

            self._verify_model_files(local_root)
            record.download_progress = 100.0
            record.status = BaseModelStatus.READY
            record.verified_at = datetime.now(timezone.utc)
            record.size_gb = round(self._dir_size_gb(local_root), 2)

            storage_key = f"{paths.folder_base_models}/{record.name}"
            if settings.resolved_storage_backend == "s3":
                upload_directory(local_root, storage_key)
                record.storage_key = storage_key
            else:
                record.storage_key = str(local_root)

            record.error_message = None
            db.commit()
            db.refresh(record)
            logger.info("Base model %s downloaded and verified at %s", record.name, local_root)
            return record
        except Exception as exc:
            record.status = BaseModelStatus.FAILED
            record.error_message = str(exc)
            db.commit()
            logger.exception("Base model download failed for %s", record.name)
            raise ModelDownloadError(str(exc)) from exc

    @staticmethod
    def _verify_model_files(model_dir: Path) -> None:
        config = model_dir / "config.json"
        if not config.exists():
            raise ModelDownloadError("Missing config.json — download may be incomplete.")
        weight_files = list(model_dir.glob("*.safetensors")) + list(model_dir.glob("*.bin"))
        if not weight_files:
            raise ModelDownloadError("No model weight files found after download.")

    @staticmethod
    def _dir_size_gb(path: Path) -> float:
        total = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
        return total / (1024**3)

    def delete_local_cache(self, record: BaseModelRecord) -> None:
        if record.local_path:
            path = Path(record.local_path)
            if path.exists():
                shutil.rmtree(path, ignore_errors=True)

    def to_dict(self, record: BaseModelRecord) -> dict[str, Any]:
        return {
            "id": record.id,
            "name": record.name,
            "huggingface_id": record.huggingface_id,
            "version": record.version,
            "local_path": record.local_path,
            "storage_key": record.storage_key,
            "size_gb": record.size_gb,
            "status": record.status.value,
            "download_progress": record.download_progress,
            "error_message": record.error_message,
            "verified_at": record.verified_at.isoformat() if record.verified_at else None,
            "created_at": record.created_at.isoformat(),
            "updated_at": record.updated_at.isoformat(),
        }
