"""Generate and persist training dataset artifacts from PDF processing."""

from __future__ import annotations

import json
import logging
from typing import Any

from backend.services.pipeline.alignment import normalize_record
from backend.services.storage import (
    FOLDER_PROCESSED_EXTRACTED,
    FOLDER_PROCESSED_IMAGES,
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


class DatasetGeneratorService:
    """Upload OCR text, page images, JSON, and JSONL artifacts to object storage."""

    def upload_artifacts(
        self,
        *,
        dataset_id: str,
        raw_text: str,
        records: list[dict],
        page_images: list[tuple[int, bytes]] | None = None,
    ) -> dict[str, Any]:
        storage = get_storage_service()
        paths: dict[str, str] = {}
        pairs = records_to_pair_list(records)

        try:
            if page_images:
                image_paths: list[str] = []
                for page_index, png_bytes in page_images:
                    _, image_path = storage.upload(
                        data=png_bytes,
                        filename=f"{dataset_id}_page_{page_index + 1}.png",
                        content_type="image/png",
                        folder=FOLDER_PROCESSED_IMAGES,
                    )
                    image_paths.append(image_path)
                paths["images"] = ",".join(image_paths)

            _, extracted_path = storage.upload(
                data=raw_text.encode("utf-8"),
                filename=f"{dataset_id}_extracted.txt",
                content_type="text/plain; charset=utf-8",
                folder=FOLDER_PROCESSED_EXTRACTED,
            )
            paths["extracted"] = extracted_path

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
            "DATASET_CREATED dataset=%s pairs=%d paths=%s",
            dataset_id,
            len(pairs),
            paths,
        )
        return {
            "artifact_paths": paths,
            "extracted_pairs_count": len(pairs),
        }
