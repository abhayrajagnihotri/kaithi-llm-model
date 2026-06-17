"""Pydantic schemas for dataset API responses."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from backend.models.dataset import Dataset
from backend.services.storage import public_storage_reference


class DatasetUploadResponse(BaseModel):
    success: bool
    dataset_id: Optional[str] = None
    status: Optional[str] = None
    file_url: Optional[str] = None
    message: Optional[str] = None
    error: Optional[str] = None


class DatasetItem(BaseModel):
    id: str
    user_id: str
    file_name: str
    file_path: str
    file_url: str
    file_type: str
    file_size: int
    language: str
    status: str
    validation_score: Optional[float] = None
    quality_score: Optional[float] = None
    processing_status: Optional[str] = None
    validation_status: Optional[str] = None
    storage_provider: str
    error_message: Optional[str] = None
    processed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class DatasetListResponse(BaseModel):
    success: bool = True
    datasets: list[DatasetItem] = Field(default_factory=list)
    error: Optional[str] = None


class DatasetDetailResponse(BaseModel):
    success: bool = True
    dataset: DatasetItem
    error: Optional[str] = None


class DatasetStatisticsResponse(BaseModel):
    success: bool = True
    total_uploaded: int
    processing: int
    ready_for_training: int
    failed: int
    used_for_training: int
    error: Optional[str] = None


class ProcessingQueueResponse(BaseModel):
    success: bool = True
    pending: int = 0
    processing: int = 0
    completed: int = 0
    failed: int = 0
    error: Optional[str] = None


class ProcessingStatsResponse(BaseModel):
    success: bool = True
    total_datasets: int = 0
    total_records: int = 0
    valid_records: int = 0
    rejected_records: int = 0
    duplicate_records: int = 0
    average_quality_score: float = 0.0
    error: Optional[str] = None


class GeneratedDatasetResponse(BaseModel):
    success: bool = True
    version: str
    counts: dict = Field(default_factory=dict)
    paths: dict = Field(default_factory=dict)
    error: Optional[str] = None


def dataset_to_detail(dataset: Dataset) -> DatasetItem:
    return DatasetItem(
        id=dataset.id,
        user_id=dataset.user_id,
        file_name=dataset.file_name,
        file_path=dataset.file_path,
        file_url=public_storage_reference(
            file_path=dataset.file_path,
            file_url=dataset.file_url,
            storage_provider=dataset.storage_provider,
        ),
        file_type=dataset.file_type,
        file_size=dataset.file_size,
        language=dataset.language,
        status=dataset.status.value,
        validation_score=dataset.validation_score,
        quality_score=dataset.quality_score,
        processing_status=dataset.processing_status,
        validation_status=dataset.validation_status,
        storage_provider=dataset.storage_provider,
        error_message=dataset.error_message,
        processed_at=dataset.processed_at,
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
    )
