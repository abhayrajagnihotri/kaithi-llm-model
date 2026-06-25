"""Dataset processing pipeline — orchestrates the per-record stages and promotes
uploaded data to training-ready datasets.

Flow:
    download -> extract raw records -> run pipeline (unicode validation,
    cleaning, duplicate detection, alignment, quality scoring) ->
    write approved pairs as JSONL -> upload to training-ready -> update DB.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config.settings import get_settings
from backend.models.dataset import (
    Dataset,
    DatasetStatus,
    ProcessingStatus,
    ValidationStatus,
)
from backend.services.combined_file_parser import parse_combined_upload
from backend.services.pdf_artifacts import upload_pdf_artifacts
from backend.services.pipeline import pair_signature, run_pipeline
from backend.services.storage import (
    FOLDER_FAILED,
    FOLDER_PROCESSED,
    FOLDER_TRAINING_READY,
    TRAINING_DATA_FILENAME,
    get_storage_service,
)
from backend.services.validation import TRAINING_INSTRUCTION

logger = logging.getLogger(__name__)

_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tiff", ".tif"}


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

        dataset.processing_status = ProcessingStatus.PROCESSING.value
        db.commit()

        if not storage.exists(dataset.file_path):
            return self._failure(validation_score, "Uploaded file no longer exists in storage.")

        try:
            raw_bytes = storage.download(dataset.file_path)
        except Exception as exc:
            return self._failure(validation_score, f"Failed to read stored file: {exc}")

        metadata = self._read_upload_metadata(dataset)
        pdf_metadata: dict | None = None
        page_images: list[tuple[int, bytes]] | None = None
        if metadata.get("upload_mode") == "combined":
            metadata = {**metadata, "processing_stage": "ANALYZING"}
            db.commit()
            parsed = parse_combined_upload(raw_bytes, dataset.file_name, dataset_id=dataset.id)
            if parsed.error:
                return self._failure(validation_score, parsed.error)
            raw_records = list(parsed.records)
            if parsed.extraction_method:
                metadata = {**metadata, "pdf_extraction_method": parsed.extraction_method}
            if parsed.pdf_metadata:
                pdf_metadata = parsed.pdf_metadata
                metadata = {**metadata, **parsed.pdf_metadata}
            if parsed.page_images:
                page_images = list(parsed.page_images)
        else:
            raw_records = self._extract_raw_records(raw_bytes, dataset, metadata)
        if not raw_records:
            return self._failure(validation_score, "No records found in uploaded file.")

        if pdf_metadata is not None:
            try:
                raw_ocr_text = str(pdf_metadata.get("extracted_text") or "")
                artifact_meta = upload_pdf_artifacts(
                    dataset_id=dataset.id,
                    raw_text=raw_ocr_text,
                    records=raw_records,
                    page_images=page_images,
                )
                metadata = {**metadata, **artifact_meta, "processing_stage": "VALIDATING_DATASET"}
            except Exception as exc:
                logger.warning("PDF artifact upload failed for %s: %s", dataset.id, exc)

        existing_signatures = self._load_existing_signatures(db, dataset)
        threshold = get_settings().min_quality_score
        report = run_pipeline(
            raw_records,
            existing_signatures=existing_signatures,
            approval_threshold=threshold,
        )

        if not report.approved_pairs:
            reason = self._summarize_rejections(report)
            # Persist the computed quality so the dashboard reflects rejections.
            dataset.quality_score = round(report.average_quality_score, 2)
            dataset.validation_status = ValidationStatus.INVALID.value
            db.commit()
            return self._failure(round(report.average_quality_score / 100.0, 3), reason)

        formatted = "\n".join(
            json.dumps(pair, ensure_ascii=False) for pair in report.approved_pairs
        )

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
            return self._failure(validation_score, str(exc))

        quality_score = round(report.average_quality_score, 2)
        effective_score = round(quality_score / 100.0, 3)

        dataset.file_url = ready_url
        dataset.file_path = ready_path
        dataset.validation_score = effective_score
        dataset.quality_score = quality_score
        dataset.validation_status = (
            ValidationStatus.VALID.value if report.valid_records else ValidationStatus.INVALID.value
        )
        dataset.processing_status = ProcessingStatus.COMPLETED.value
        dataset.processed_file_path = ready_path
        dataset.processed_at = datetime.now(timezone.utc)
        dataset.metadata_json = json.dumps(
            {
                **metadata,
                "processing_stage": "TRAINING_READY",
                "original_url": processed_url,
                "original_path": processed_path,
                "training_record_path": ready_path,
                "language": dataset.language,
                "instruction": TRAINING_INSTRUCTION,
                "pipeline_report": report.to_dict(),
                "pair_signatures": [
                    pair_signature(pair.get("input"), pair.get("output"))
                    for pair in report.approved_pairs
                ],
            },
            ensure_ascii=False,
        )
        dataset.status = DatasetStatus.READY_FOR_TRAINING
        dataset.error_message = None
        db.commit()

        logger.info(
            "Dataset %s READY_FOR_TRAINING (records=%d valid=%d dup=%d quality=%.1f)",
            dataset.id,
            report.total_records,
            report.valid_records,
            report.duplicate_records,
            quality_score,
        )
        return ProcessResult(
            success=True,
            validation_score=effective_score,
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
        quality_score: float | None = None,
    ) -> None:
        storage = get_storage_service()
        self._mark_failed_storage(dataset, storage, error_message)
        dataset.status = DatasetStatus.FAILED
        dataset.processing_status = ProcessingStatus.FAILED.value
        dataset.validation_status = ValidationStatus.INVALID.value
        dataset.validation_score = validation_score
        if quality_score is not None:
            dataset.quality_score = round(quality_score, 2)
        dataset.error_message = error_message
        dataset.processed_at = datetime.now(timezone.utc)
        db.commit()
        logger.warning("Dataset %s marked FAILED: %s", dataset.id, error_message)

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _failure(validation_score: float, error_message: str) -> ProcessResult:
        return ProcessResult(
            success=False,
            validation_score=validation_score,
            metadata_json=None,
            error_message=error_message,
            file_url=None,
            file_path=None,
        )

    @staticmethod
    def _summarize_rejections(report) -> str:
        if report.duplicate_records and report.duplicate_records == report.total_records:
            return "All records are duplicates of previously processed data."
        messages: list[str] = []
        for result in report.results:
            messages.extend(result.errors)
        unique = list(dict.fromkeys(messages))
        if unique:
            return "No valid training pairs after processing: " + "; ".join(unique[:5])
        return "No valid training pairs found after processing."

    def _load_existing_signatures(self, db: Session, dataset: Dataset) -> set[str]:
        """Collect pair signatures from previously processed datasets for dedup."""
        signatures: set[str] = set()
        rows = db.scalars(
            select(Dataset.metadata_json).where(
                Dataset.id != dataset.id,
                Dataset.metadata_json.is_not(None),
                Dataset.status.in_(
                    [DatasetStatus.READY_FOR_TRAINING, DatasetStatus.USED_FOR_TRAINING]
                ),
            )
        )
        for raw in rows:
            if not raw:
                continue
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                continue
            for sig in payload.get("pair_signatures", []) if isinstance(payload, dict) else []:
                if isinstance(sig, str):
                    signatures.add(sig)
        return signatures

    def _extract_raw_records(self, raw_bytes: bytes, dataset: Dataset, metadata: dict) -> list[dict]:
        meta_kaithi = str(metadata.get("kaithi_text") or "").strip()
        meta_hindi = str(metadata.get("hindi_text") or "").strip()
        ext = self._extension(dataset.file_name)

        if dataset.file_type.startswith("image/") or ext in _IMAGE_EXTENSIONS:
            return [
                {
                    "kaithi_text": meta_kaithi or dataset.file_path,
                    "hindi": meta_hindi,
                }
            ]

        text = raw_bytes.decode("utf-8", errors="replace").strip()
        records: list[dict] = []

        if ext == ".jsonl":
            for line in text.splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    parsed = json.loads(stripped)
                except json.JSONDecodeError:
                    continue
                if isinstance(parsed, dict):
                    records.append(self._merge_metadata(parsed, meta_kaithi, meta_hindi))
        elif ext == ".json":
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, list):
                records = [
                    self._merge_metadata(item, meta_kaithi, meta_hindi)
                    for item in parsed
                    if isinstance(item, dict)
                ]
            elif isinstance(parsed, dict):
                records.append(self._merge_metadata(parsed, meta_kaithi, meta_hindi))
        else:  # plain text — treat file content as Kaithi script
            if text:
                records.append(
                    {"kaithi_script": text, "kaithi_text": meta_kaithi, "hindi": meta_hindi}
                )

        if not records and (meta_kaithi or meta_hindi):
            records.append({"kaithi_text": meta_kaithi, "hindi": meta_hindi})
        return records

    @staticmethod
    def _merge_metadata(record: dict, meta_kaithi: str, meta_hindi: str) -> dict:
        merged = dict(record)
        hindi_keys = ("hindi", "output", "hindi_translation", "translation", "target")
        kaithi_text_keys = ("kaithi_text", "kaithi_transliteration", "transcript")
        if meta_hindi and not any(merged.get(k) for k in hindi_keys):
            merged["hindi"] = meta_hindi
        if meta_kaithi and not any(merged.get(k) for k in kaithi_text_keys):
            merged["kaithi_text"] = meta_kaithi
        return merged

    @staticmethod
    def _extension(filename: str) -> str:
        return f".{filename.rsplit('.', 1)[-1].lower()}" if "." in filename else ""

    @staticmethod
    def _read_upload_metadata(dataset: Dataset) -> dict:
        if not dataset.metadata_json:
            return {}
        try:
            payload = json.loads(dataset.metadata_json)
        except json.JSONDecodeError:
            return {}
        return payload if isinstance(payload, dict) else {}

    @staticmethod
    def _mark_failed_storage(dataset: Dataset, storage, error_message: str) -> None:
        try:
            if storage.exists(dataset.file_path):
                storage.move(dataset.file_path, FOLDER_FAILED, dataset.file_name)
        except Exception as exc:
            logger.error("Could not move failed dataset %s: %s (%s)", dataset.id, error_message, exc)
