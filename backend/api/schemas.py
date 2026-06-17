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
    storage_provider: str
    error_message: Optional[str] = None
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
        storage_provider=dataset.storage_provider,
        error_message=dataset.error_message,
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
    )
