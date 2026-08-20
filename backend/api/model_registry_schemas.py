"""Model registry API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from backend.models.model_registry import ModelRegistry


class ModelRegistryItem(BaseModel):
    id: str
    model_name: str
    version: str
    training_job_id: Optional[str] = None
    dataset_version: Optional[str] = None
    base_model: Optional[str] = None
    training_status: Optional[str] = None
    checkpoint_path: Optional[str] = None
    gpu_used: Optional[str] = None
    training_logs: Optional[str] = None
    deployment_status: Optional[str] = None
    path: str
    accuracy: float
    evaluation_report_path: Optional[str] = None
    status: str
    created_at: datetime
    updated_at: datetime
    deployed_at: Optional[datetime] = None


class ModelRegistryListResponse(BaseModel):
    success: bool = True
    models: list[ModelRegistryItem] = Field(default_factory=list)


class ModelRegistryDetailResponse(BaseModel):
    success: bool = True
    model: ModelRegistryItem


class ModelLifecycleActionResponse(BaseModel):
    success: bool = True
    model: ModelRegistryItem
    message: str


class ActiveModelResponse(BaseModel):
    success: bool = True
    model: Optional[ModelRegistryItem] = None
    message: str = ""


def model_to_item(entry: ModelRegistry) -> ModelRegistryItem:
    return ModelRegistryItem(
        id=entry.id,
        model_name=entry.model_name,
        version=entry.version,
        training_job_id=entry.training_job_id,
        dataset_version=entry.dataset_version,
        base_model=entry.base_model,
        training_status=entry.training_status,
        checkpoint_path=entry.checkpoint_path or entry.path,
        gpu_used=entry.gpu_used,
        training_logs=entry.training_logs,
        deployment_status=entry.deployment_status or entry.status.value,
        path=entry.path,
        accuracy=entry.accuracy,
        evaluation_report_path=entry.evaluation_report_path,
        status=entry.status.value,
        created_at=entry.created_at,
        updated_at=entry.updated_at,
        deployed_at=entry.deployed_at,
    )
