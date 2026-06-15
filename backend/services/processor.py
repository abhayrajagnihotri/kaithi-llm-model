"""Dataset processing pipeline — cleaning, formatting, training-ready promotion."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session

from backend.models.dataset import Dataset, DatasetStatus
from backend.services.storage import (
    FOLDER_FAILED,
    FOLDER_PROCESSED,
    FOLDER_TRAINING_READY,
    TRAINING_DATA_FILENAME,
    get_storage_service,
)
from backend.services.validation import TRAINING_INSTRUCTION

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProcessResult:
    success: bool
    validation_score: float
    metadata_json: str | None
    error_message: str | None
    file_url: str | None
    file_path: str | None


class DatasetProcessor:
    """Uploaded → validated → cleaned → formatted → training-ready."""

    def process(self, db: Session, dataset: Dataset, *, validation_score: float) -> ProcessResult:
        storage = get_storage_service()

        if not storage.exists(dataset.file_path):
            return ProcessResult(
                success=False,
                validation_score=validation_score,
                metadata_json=None,
                error_message="Uploaded file no longer exists in storage.",
                file_url=None,
                file_path=None,
            )

        try:
            raw_bytes = storage.download(dataset.file_path)
        except Exception as exc:
            return ProcessResult(
                success=False,
                validation_score=validation_score,
                metadata_json=None,
                error_message=f"Failed to read stored file: {exc}",
                file_url=None,
                file_path=None,
            )

        cleaned = self._clean_content(raw_bytes, dataset.file_type, dataset.file_name)
        if not cleaned.strip() and not dataset.file_type.startswith("image/"):
            return ProcessResult(
                success=False,
                validation_score=validation_score,
                metadata_json=None,
                error_message="No valid samples found after cleaning.",
                file_url=None,
                file_path=None,
            )

        kaithi_input, hindi_output = self._extract_training_pair(
            cleaned,
            dataset.file_type,
            dataset.file_path,
        )
        formatted = self._format_for_training(kaithi_input, hindi_output)

        try:
            processed_url, processed_path = storage.move(
                dataset.file_path,
                FOLDER_PROCESSED,
                dataset.file_name,
            )
            ready_url, ready_path = storage.upload(
                data=formatted.encode("utf-8"),
                filename=f"{dataset.id}_{TRAINING_DATA_FILENAME}",
                content_type="application/x-ndjson",
                folder=FOLDER_TRAINING_READY,
            )
        except Exception as exc:
            self._mark_failed_storage(dataset, storage, str(exc))
            return ProcessResult(
                success=False,
                validation_score=validation_score,
                metadata_json=None,
                error_message=str(exc),
                file_url=None,
                file_path=None,
            )

        dataset.file_url = ready_url
        dataset.file_path = ready_path
        dataset.validation_score = validation_score
        dataset.metadata_json = json.dumps(
            {
                "original_url": processed_url,
                "original_path": processed_path,
                "training_record_path": ready_path,
                "language": dataset.language,
                "instruction": TRAINING_INSTRUCTION,
            },
            ensure_ascii=False,
        )
        dataset.status = DatasetStatus.READY_FOR_TRAINING
        dataset.error_message = None
        db.commit()

        logger.info("Dataset %s moved to READY_FOR_TRAINING", dataset.id)
        return ProcessResult(
            success=True,
            validation_score=validation_score,
            metadata_json=dataset.metadata_json,
            error_message=None,
            file_url=ready_url,
            file_path=ready_path,
        )

    def mark_failed(
        self,
        db: Session,
        dataset: Dataset,
        *,
        validation_score: float,
        error_message: str,
    ) -> None:
        storage = get_storage_service()
        self._mark_failed_storage(dataset, storage, error_message)
        dataset.status = DatasetStatus.FAILED
        dataset.validation_score = validation_score
        dataset.error_message = error_message
        db.commit()
        logger.warning("Dataset %s marked FAILED: %s", dataset.id, error_message)

    @staticmethod
    def _clean_content(data: bytes, file_type: str, filename: str) -> str:
        ext = f".{filename.rsplit('.', 1)[-1].lower()}" if "." in filename else ""

        if file_type.startswith("image/") or ext in {".png", ".jpg", ".jpeg", ".tiff", ".tif"}:
            return f"image://{filename}"

        text = data.decode("utf-8", errors="replace")

        if ext == ".jsonl":
            lines = []
            for line in text.splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    parsed = json.loads(stripped)
                    if isinstance(parsed, dict):
                        lines.append(json.dumps(parsed, ensure_ascii=False))
                except json.JSONDecodeError:
                    continue
            return "\n".join(lines)

        if ext == ".json":
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    return json.dumps(parsed, ensure_ascii=False)
            except json.JSONDecodeError:
                return ""
            return ""

        return "\n".join(line.strip() for line in text.splitlines() if line.strip())

    @staticmethod
    def _extract_training_pair(cleaned: str, file_type: str, file_path: str) -> tuple[str, str]:
        if cleaned.startswith("image://") or file_type.startswith("image/"):
            return file_path, ""

        if cleaned.startswith("{"):
            try:
                record = json.loads(cleaned)
            except json.JSONDecodeError:
                return cleaned, ""
            if isinstance(record, dict):
                kaithi = str(
                    record.get("input")
                    or record.get("kaithi")
                    or record.get("kaithi_text")
                    or record.get("source")
                    or cleaned
                )
                hindi = str(
                    record.get("output")
                    or record.get("hindi")
                    or record.get("hindi_translation")
                    or record.get("translation")
                    or record.get("target")
                    or ""
                )
                return kaithi.strip(), hindi.strip()
            return cleaned, ""

        return cleaned, ""

    @staticmethod
    def _format_for_training(kaithi_input: str, hindi_output: str) -> str:
        record = {
            "instruction": TRAINING_INSTRUCTION,
            "input": kaithi_input,
            "output": hindi_output,
        }
        return json.dumps(record, ensure_ascii=False)

    @staticmethod
    def _mark_failed_storage(dataset: Dataset, storage, error_message: str) -> None:
        try:
            if storage.exists(dataset.file_path):
                storage.move(dataset.file_path, FOLDER_FAILED, dataset.file_name)
        except Exception as exc:
            logger.error("Could not move failed dataset %s: %s (%s)", dataset.id, error_message, exc)
