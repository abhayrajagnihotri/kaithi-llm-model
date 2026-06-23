"""Persist intermediate PDF processing artifacts to object storage."""

from __future__ import annotations

import json
import logging
from typing import Any

from backend.services.pipeline.alignment import normalize_record
from backend.services.storage import (
    FOLDER_PROCESSED_JSON,
    FOLDER_PROCESSED_JSONL,
    FOLDER_PROCESSED_OCR,
    StorageError,
    get_storage_service,
)

logger = logging.getLogger(__name__)


def records_to_pair_list(records: list[dict]) -> list[dict[str, str]]:
    pairs: list[dict[str, str]] = []
    for record in records:
        normalized = normalize_record(record)
        kaithi = normalized.preferred_source()
        hindi = normalized.hindi.strip()
        if kaithi and hindi:
            pairs.append({"kaithi": kaithi, "hindi": hindi})
    return pairs


def upload_pdf_artifacts(
    *,
    dataset_id: str,
    raw_text: str,
    records: list[dict],
) -> dict[str, Any]:
    """Upload OCR text, JSON, and JSONL artifacts. Returns storage path metadata."""
    storage = get_storage_service()
    paths: dict[str, str] = {}
    pairs = records_to_pair_list(records)

    try:
        _, ocr_path = storage.upload(
            data=raw_text.encode("utf-8"),
            filename=f"{dataset_id}_ocr.txt",
            content_type="text/plain; charset=utf-8",
            folder=FOLDER_PROCESSED_OCR,
        )
        paths["ocr"] = ocr_path

        json_payload = json.dumps(pairs, ensure_ascii=False, indent=2).encode("utf-8")
        _, json_path = storage.upload(
            data=json_payload,
            filename=f"{dataset_id}_dataset.json",
            content_type="application/json; charset=utf-8",
            folder=FOLDER_PROCESSED_JSON,
        )
        paths["json"] = json_path

        jsonl_payload = (
            "\n".join(json.dumps(pair, ensure_ascii=False) for pair in pairs).encode("utf-8")
        )
        if jsonl_payload:
            jsonl_payload += b"\n"
        _, jsonl_path = storage.upload(
            data=jsonl_payload,
            filename=f"{dataset_id}_dataset.jsonl",
            content_type="application/x-ndjson; charset=utf-8",
            folder=FOLDER_PROCESSED_JSONL,
        )
        paths["jsonl"] = jsonl_path
    except StorageError as exc:
        logger.error("Failed to upload PDF artifacts for dataset %s: %s", dataset_id, exc)
        raise

    logger.info(
        "Uploaded PDF artifacts for dataset %s (pairs=%d paths=%s)",
        dataset_id,
        len(pairs),
        paths,
    )
    return {
        "artifact_paths": paths,
        "extracted_pairs_count": len(pairs),
    }
