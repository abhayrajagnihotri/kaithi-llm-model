"""Validate training dataset files before fine-tuning."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_REQUIRED_FIELDS = ("kaithi_text", "hindi_text")


class TrainingDatasetValidationError(ValueError):
    """Dataset is missing required structure for training."""


def validate_jsonl_file(path: Path, *, min_rows: int = 1) -> dict[str, Any]:
    """Validate a local JSONL training file."""
    if not path.exists():
        raise TrainingDatasetValidationError(f"Dataset file not found: {path.name}")

    size_bytes = path.stat().st_size
    if size_bytes == 0:
        raise TrainingDatasetValidationError(f"Dataset file is empty: {path.name}")

    rows = 0
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                row = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise TrainingDatasetValidationError(
                    f"Invalid JSON on line {line_no} in {path.name}: {exc}"
                ) from exc
            if not isinstance(row, dict):
                raise TrainingDatasetValidationError(
                    f"Line {line_no} in {path.name} must be a JSON object."
                )
            missing = [field for field in _REQUIRED_FIELDS if not str(row.get(field, "")).strip()]
            if missing:
                raise TrainingDatasetValidationError(
                    f"Dataset missing required {', '.join(missing)} field "
                    f"(line {line_no} in {path.name})."
                )
            rows += 1

    if rows < min_rows:
        raise TrainingDatasetValidationError(
            f"Dataset {path.name} must contain at least {min_rows} training row(s)."
        )

    logger.info(
        json.dumps(
            {
                "event": "training_dataset_validated",
                "file": path.name,
                "rows": rows,
                "size_bytes": size_bytes,
            }
        )
    )
    return {"rows": rows, "size_bytes": size_bytes, "file": path.name}


def validate_training_splits(train_path: Path, validation_path: Path) -> dict[str, Any]:
    train_stats = validate_jsonl_file(train_path, min_rows=1)
    val_stats = validate_jsonl_file(validation_path, min_rows=1)
    return {"train": train_stats, "validation": val_stats}
