"""Centralized upload result scoring — one score per upload, tied to outcome."""

from __future__ import annotations

from backend.models.dataset import Dataset, UploadStatus


class UploadScoringService:
    """Persist upload outcome and a user-facing quality score (0–100)."""

    @staticmethod
    def mark_pending(dataset: Dataset) -> None:
        dataset.upload_status = UploadStatus.PENDING.value
        dataset.score = None

    @staticmethod
    def apply_success(dataset: Dataset, *, quality_score: float) -> None:
        rounded = round(max(0.0, min(100.0, quality_score)), 2)
        dataset.upload_status = UploadStatus.SUCCESS.value
        dataset.score = rounded
        dataset.quality_score = rounded
        dataset.validation_score = round(rounded / 100.0, 3)

    @staticmethod
    def apply_failure(dataset: Dataset) -> None:
        dataset.upload_status = UploadStatus.FAILED.value
        dataset.score = 0.0
        dataset.quality_score = 0.0
        dataset.validation_score = 0.0
