"""Build consolidated train/validation JSONL files for fine-tuning."""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config.training import get_training_config
from backend.models.dataset import Dataset, DatasetStatus
from backend.models.training_job import TrainingJob
from backend.services.storage import StorageError, get_storage_service

logger = logging.getLogger(__name__)

INSTRUCTION = "Translate Kaithi script to Hindi"


@dataclass(frozen=True)
class BuiltTrainingDataset:
    dataset_dir: Path
    train_path: Path
    validation_path: Path
    test_path: Path
    train_count: int
    validation_count: int
    test_count: int
    duplicate_removed: int
    invalid_removed: int


class TrainingDatasetBuilder:
    """Fetch READY/USED datasets and produce train.jsonl + validation.jsonl."""

    def build_for_job(self, db: Session, job: TrainingJob) -> BuiltTrainingDataset:
        config = get_training_config()
        dataset_ids = json.loads(job.dataset_ids_json or "[]")
        if not dataset_ids:
            raise ValueError("Training job has no dataset snapshot.")

        datasets = list(db.scalars(select(Dataset).where(Dataset.id.in_(dataset_ids))))

        records: list[dict[str, str]] = []
        seen_inputs: set[str] = set()
        duplicate_removed = 0
        invalid_removed = 0
        storage = get_storage_service()

        for dataset in datasets:
            if dataset.status not in {
                DatasetStatus.READY_FOR_TRAINING,
                DatasetStatus.USED_FOR_TRAINING,
            }:
                invalid_removed += 1
                continue

            try:
                raw = storage.download(dataset.file_path)
            except StorageError as exc:
                logger.warning("Skipping dataset %s: %s", dataset.id, exc)
                invalid_removed += 1
                continue

            parsed_records = self._parse_training_records(raw, dataset)
            for record in parsed_records:
                if not self._valid_pair(record):
                    invalid_removed += 1
                    continue
                input_hash = hashlib.sha256(record["input"].encode("utf-8")).hexdigest()
                if input_hash in seen_inputs:
                    duplicate_removed += 1
                    continue
                seen_inputs.add(input_hash)
                records.append(record)

        if not records:
            raise ValueError("No valid training records found after preparation.")

        train_records, val_records, test_records = self._split_records(
            records, config.validation_split
        )

        output_root = Path(config.training_output_root) / job.job_id / "training_dataset"
        output_root.mkdir(parents=True, exist_ok=True)
        train_path = output_root / "train.jsonl"
        validation_path = output_root / "validation.jsonl"
        test_path = output_root / "test.jsonl"

        self._write_jsonl(train_path, train_records)
        self._write_jsonl(validation_path, val_records)
        self._write_jsonl(test_path, test_records)

        snapshot_path = output_root / "dataset_snapshot.json"
        snapshot_path.write_text(
            json.dumps(
                {
                    "job_id": job.job_id,
                    "dataset_version": job.dataset_version,
                    "dataset_ids": dataset_ids,
                    "train_count": len(train_records),
                    "validation_count": len(val_records),
                    "test_count": len(test_records),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        job.dataset_snapshot_path = str(snapshot_path)

        logger.info(
            "Built training dataset for %s: train=%d val=%d test=%d dup_removed=%d invalid=%d",
            job.job_id,
            len(train_records),
            len(val_records),
            len(test_records),
            duplicate_removed,
            invalid_removed,
        )

        return BuiltTrainingDataset(
            dataset_dir=output_root,
            train_path=train_path,
            validation_path=validation_path,
            test_path=test_path,
            train_count=len(train_records),
            validation_count=len(val_records),
            test_count=len(test_records),
            duplicate_removed=duplicate_removed,
            invalid_removed=invalid_removed,
        )

    @staticmethod
    def _split_records(
        records: list[dict[str, str]], validation_split: float
    ) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
        """Split into train/validation/test.

        Validation and test each receive ``validation_split`` of the data
        (default 0.1 → 80/10/10). Validation always gets at least one record to
        preserve evaluation; test receives the remainder.
        """
        total = len(records)
        if total == 1:
            return records, records[-1:], []

        test_split = validation_split
        train_end = max(1, int(total * (1 - validation_split - test_split)))
        val_end = min(total, train_end + max(1, int(total * validation_split)))
        train = records[:train_end]
        val = records[train_end:val_end] or records[-1:]
        test = records[val_end:]
        return train, val, test

    @staticmethod
    def _parse_training_records(raw: bytes, dataset: Dataset) -> list[dict[str, str]]:
        text = raw.decode("utf-8", errors="replace").strip()
        if not text:
            return []

        records: list[dict[str, str]] = []
        if text.startswith("{"):
            try:
                payload = json.loads(text)
            except json.JSONDecodeError:
                return []
            if isinstance(payload, dict):
                records.append(TrainingDatasetBuilder._normalize_record(payload, dataset))
            return records

        for line in text.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            try:
                payload = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                records.append(TrainingDatasetBuilder._normalize_record(payload, dataset))

        if not records and text:
            records.append(
                {
                    "instruction": INSTRUCTION,
                    "input": text[:4000],
                    "output": "",
                }
            )
        return records

    @staticmethod
    def _normalize_record(payload: dict, dataset: Dataset) -> dict[str, str]:
        instruction = str(
            payload.get("instruction")
            or payload.get("prompt")
            or INSTRUCTION
        )
        kaithi_input = str(
            payload.get("input")
            or payload.get("kaithi")
            or payload.get("kaithi_text")
            or payload.get("source")
            or dataset.file_path
        )
        hindi_output = str(
            payload.get("output")
            or payload.get("hindi")
            or payload.get("hindi_translation")
            or payload.get("translation")
            or payload.get("target")
            or ""
        )
        return {
            "instruction": instruction,
            "input": kaithi_input.strip(),
            "output": hindi_output.strip(),
        }

    @staticmethod
    def _valid_pair(record: dict[str, str]) -> bool:
        return bool(record.get("input", "").strip()) and bool(record.get("output", "").strip())

    @staticmethod
    def _write_jsonl(path: Path, records: list[dict[str, str]]) -> None:
        with path.open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
