"""Training dataset generator.

Stage 6 of the dataset processing pipeline. Takes approved, aligned training
pairs and produces train/validation/test JSONL splits (default 80/10/10),
uploading them to DigitalOcean Spaces under ``processed/datasets/``.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

from backend.services.storage import FOLDER_PROCESSED_DATASETS, StorageService, get_storage_service

logger = logging.getLogger(__name__)

DEFAULT_SPLITS = (0.8, 0.1, 0.1)


@dataclass(frozen=True)
class GeneratedDataset:
    version: str
    train_count: int
    validation_count: int
    test_count: int
    train_path: str
    validation_path: str
    test_path: str
    paths: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "counts": {
                "train": self.train_count,
                "validation": self.validation_count,
                "test": self.test_count,
                "total": self.train_count + self.validation_count + self.test_count,
            },
            "paths": self.paths,
        }


def split_records(
    records: list[dict],
    splits: tuple[float, float, float] = DEFAULT_SPLITS,
) -> tuple[list[dict], list[dict], list[dict]]:
    """Split records into (train, validation, test).

    Guarantees that validation and test receive at least one record when the
    dataset is large enough to be split at all (>= 3 records).
    """
    total = len(records)
    if total == 0:
        return [], [], []
    if total < 3:
        # Too few to split meaningfully — everything goes to train.
        return list(records), [], []

    train_ratio, val_ratio, _ = splits
    train_end = int(total * train_ratio)
    val_end = train_end + max(1, int(total * val_ratio))
    # Ensure test gets at least one record.
    val_end = min(val_end, total - 1)
    train_end = min(train_end, val_end - 1) if val_end - 1 >= 1 else train_end

    train = records[:train_end]
    validation = records[train_end:val_end]
    test = records[val_end:]
    if not train:
        train = records[:1]
    return train, validation, test


def _to_jsonl(records: list[dict]) -> bytes:
    return ("\n".join(json.dumps(r, ensure_ascii=False) for r in records) + ("\n" if records else "")).encode("utf-8")


def generate_dataset(
    approved_pairs: list[dict],
    *,
    version: str,
    splits: tuple[float, float, float] = DEFAULT_SPLITS,
    storage: StorageService | None = None,
) -> GeneratedDataset:
    """Build and upload train/validation/test JSONL splits to object storage."""
    if not approved_pairs:
        raise ValueError("No approved training pairs to generate a dataset from.")

    storage = storage or get_storage_service()
    train, validation, test = split_records(approved_pairs, splits)

    folder = f"{FOLDER_PROCESSED_DATASETS}/{version}"
    paths: dict[str, str] = {}
    for name, split in (("train", train), ("validation", validation), ("test", test)):
        try:
            _, path = storage.upload(
                data=_to_jsonl(split),
                filename=f"{name}.jsonl",
                content_type="application/x-ndjson",
                folder=folder,
            )
            paths[name] = path
            logger.info("Uploaded %s split (%d records) to %s", name, len(split), path)
        except Exception as exc:
            logger.error("Failed to upload %s split for version %s: %s", name, version, exc)
            raise

    logger.info(
        "Generated dataset %s: train=%d val=%d test=%d",
        version,
        len(train),
        len(validation),
        len(test),
    )

    return GeneratedDataset(
        version=version,
        train_count=len(train),
        validation_count=len(validation),
        test_count=len(test),
        train_path=paths["train"],
        validation_path=paths["validation"],
        test_path=paths["test"],
        paths=paths,
    )
