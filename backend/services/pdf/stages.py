"""Granular processing stages for PDF dataset uploads."""

from __future__ import annotations

from enum import Enum


class ProcessingStage(str, Enum):
    UPLOADED = "UPLOADED"
    ANALYZING = "ANALYZING"
    OCR_PROCESSING = "OCR_PROCESSING"
    EXTRACTING_DATA = "EXTRACTING_DATA"
    VALIDATING_DATASET = "VALIDATING_DATASET"
    TRAINING_READY = "TRAINING_READY"
    FAILED = "FAILED"


STAGE_LABELS: dict[str, str] = {
    ProcessingStage.UPLOADED.value: "Uploaded",
    ProcessingStage.ANALYZING.value: "Analyzing",
    ProcessingStage.OCR_PROCESSING.value: "OCR Processing",
    ProcessingStage.EXTRACTING_DATA.value: "Extracting Data",
    ProcessingStage.VALIDATING_DATASET.value: "Validating Dataset",
    ProcessingStage.TRAINING_READY.value: "Training Ready",
    ProcessingStage.FAILED.value: "Failed",
}
