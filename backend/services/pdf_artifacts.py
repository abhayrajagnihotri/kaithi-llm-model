"""Persist intermediate PDF processing artifacts to object storage."""

from __future__ import annotations

from typing import Any

from backend.services.pdf.dataset_generator import DatasetGeneratorService, records_to_pair_list

__all__ = ["upload_pdf_artifacts", "records_to_pair_list"]


def upload_pdf_artifacts(
    *,
    dataset_id: str,
    raw_text: str,
    records: list[dict],
    page_images: list[tuple[int, bytes]] | None = None,
) -> dict[str, Any]:
    return DatasetGeneratorService().upload_artifacts(
        dataset_id=dataset_id,
        raw_text=raw_text,
        records=records,
        page_images=page_images,
    )
