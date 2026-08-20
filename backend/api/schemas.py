"""Pydantic schemas for dataset API responses."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from backend.models.dataset import Dataset
from backend.models.dataset_version import DatasetVersion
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
    upload_status: Optional[str] = None
    score: Optional[float] = None
    validation_score: Optional[float] = None
    quality_score: Optional[float] = None
    processing_status: Optional[str] = None
    validation_status: Optional[str] = None
    storage_provider: str
    error_message: Optional[str] = None
    processing_stage: Optional[str] = None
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


class DatasetVersionItem(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    version: str
    status: str
    total_records: int
    valid_records: int
    rejected_records: int
    duplicate_records: int
    quality_score: Optional[float] = None
    storage_path: str
    train_count: int
    validation_count: int
    test_count: int
    created_by: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class DatasetVersionListResponse(BaseModel):
    success: bool = True
    versions: list[DatasetVersionItem] = Field(default_factory=list)
    error: Optional[str] = None


class DatasetVersionDetailResponse(BaseModel):
    success: bool = True
    version: DatasetVersionItem
    source_upload_ids: list[str] = Field(default_factory=list)
    download_links: dict = Field(default_factory=dict)
    error: Optional[str] = None


class DatasetVersionStatsResponse(BaseModel):
    success: bool = True
    total_versions: int = 0
    ready_versions: int = 0
    draft_versions: int = 0
    average_quality_score: float = 0.0
    error: Optional[str] = None


class DatasetVersionCreateResponse(BaseModel):
    success: bool = True
    version: Optional[DatasetVersionItem] = None
    error: Optional[str] = None


def dataset_version_to_item(version: DatasetVersion) -> DatasetVersionItem:
    return DatasetVersionItem(
        id=version.id,
        name=version.name,
        description=version.description,
        version=version.version,
        status=version.status.value,
        total_records=version.total_records,
        valid_records=version.valid_records,
        rejected_records=version.rejected_records,
        duplicate_records=version.duplicate_records,
        quality_score=version.quality_score,
        storage_path=version.storage_path,
        train_count=version.train_count,
        validation_count=version.validation_count,
        test_count=version.test_count,
        created_by=version.created_by,
        created_at=version.created_at,
        updated_at=version.updated_at,
    )


def _extract_processing_stage(dataset: Dataset) -> str | None:
    if not dataset.metadata_json:
        return None
    try:
        payload = json.loads(dataset.metadata_json)
    except json.JSONDecodeError:
        return None
    if isinstance(payload, dict):
        stage = payload.get("processing_stage")
        return str(stage) if stage else None
    return None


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
        upload_status=getattr(dataset, "upload_status", None),
        score=getattr(dataset, "score", None),
        validation_score=dataset.validation_score,
        quality_score=dataset.quality_score,
        processing_status=dataset.processing_status,
        validation_status=dataset.validation_status,
        storage_provider=dataset.storage_provider,
        error_message=dataset.error_message,
        processing_stage=_extract_processing_stage(dataset),
        processed_at=dataset.processed_at,
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
    )
