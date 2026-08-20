"""Structured PDF pipeline log events."""

from __future__ import annotations

import logging

logger = logging.getLogger("backend.services.pdf.pipeline")

PDF_ANALYSIS_STARTED = "PDF_ANALYSIS_STARTED"
PDF_ANALYSIS_COMPLETED = "PDF_ANALYSIS_COMPLETED"
OCR_STARTED = "OCR_STARTED"
OCR_COMPLETED = "OCR_COMPLETED"
OCR_FAILED = "OCR_FAILED"
PAIR_EXTRACTION_STARTED = "PAIR_EXTRACTION_STARTED"
PAIR_EXTRACTION_COMPLETED = "PAIR_EXTRACTION_COMPLETED"
DATASET_CREATED = "DATASET_CREATED"
PDF_PROCESSING_FAILED = "PDF_PROCESSING_FAILED"


def log_pdf_event(event: str, *, dataset_id: str | None = None, **fields: object) -> None:
    parts = [event]
    if dataset_id:
        parts.append(f"dataset={dataset_id}")
    for key, value in fields.items():
        parts.append(f"{key}={value}")
    logger.info(" | ".join(parts))
