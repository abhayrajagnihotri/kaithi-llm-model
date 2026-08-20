"""Pydantic schemas for training API responses."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field

from backend.models.training_job import TrainingJob
from backend.services.training_preflight import training_display_status


class TrainingJobItem(BaseModel):
    id: str
    job_id: str
    dataset_count: int
    dataset_version: str
    dataset_version_id: Optional[str] = None
    status: str
    display_status: Optional[str] = None
    progress: float
    model_version: str
    model_name: Optional[str] = None
    training_type: Optional[str] = None
    accuracy_score: Optional[float] = None
    created_by: Optional[str] = None
    checkpoint_path: Optional[str] = None
    model_output_path: Optional[str] = None
    gpu_instance_id: Optional[str] = None
    current_step: Optional[int] = None
    total_steps: Optional[int] = None
    current_epoch: Optional[int] = None
    current_loss: Optional[float] = None
    gpu_config_id: Optional[str] = None
    cloud_provider_id: Optional[str] = None
    gpu_catalog_id: Optional[str] = None
    provider: Optional[str] = None
    gpu_type: Optional[str] = None
    estimated_cost_usd: Optional[float] = None
    total_epochs: Optional[int] = None
    estimated_completion_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    failure_reason: Optional[str] = None
    retry_count: Optional[int] = None
    last_error: Optional[str] = None
    gpu_utilization_pct: Optional[float] = None
    memory_used_mb: Optional[float] = None
    duration_seconds: Optional[float] = None


class TrainingJobDetailItem(TrainingJobItem):
    training_logs: Optional[str] = None
    dataset_ids: list[str] = Field(default_factory=list)


class TrainingStatusResponse(BaseModel):
    success: bool = True
    active: bool
    eligible_datasets: int
    threshold: int
    training_enabled: bool
    current_job: Optional[TrainingJobItem] = None


class TrainingHistoryResponse(BaseModel):
    success: bool = True
    jobs: list[TrainingJobItem] = Field(default_factory=list)


class TrainingStartResponse(BaseModel):
    success: bool = True
    job_id: str
    status: str
    message: str
    job: Optional[TrainingJobItem] = None


class TrainingConfigInput(BaseModel):
    epochs: Optional[int] = Field(default=None, ge=1, le=100)
    batch_size: Optional[int] = Field(default=None, ge=1, le=128)
    learning_rate: Optional[float] = Field(default=None, gt=0)
    max_seq_length: Optional[int] = Field(default=None, ge=64, le=4096)
    lora_rank: Optional[int] = Field(default=None, ge=1, le=256)
    lora_alpha: Optional[int] = Field(default=None, ge=1, le=512)
    lora_dropout: Optional[float] = Field(default=None, ge=0, le=1)
    use_qlora: Optional[bool] = None
    base_model: Optional[str] = Field(default=None, max_length=256)
    checkpoint_frequency: Optional[int] = Field(default=None, ge=1, le=10000)


class TrainingStartRequest(BaseModel):
    model_name: str = Field(..., min_length=1, max_length=128)
    dataset_version: Optional[str] = Field(default=None, max_length=64)
    dataset_version_id: Optional[str] = Field(default=None, max_length=36)
    training_config: Optional[TrainingConfigInput] = None
    cloud_provider_id: Optional[str] = Field(default=None, max_length=36)
    gpu_catalog_id: Optional[str] = Field(default=None, max_length=36)
    # Preferred: attach an existing GPU from the pool (created in the Admin GPU dashboard).
    gpu_instance_id: Optional[str] = Field(default=None, max_length=36)


class TrainingJobCreateRequest(BaseModel):
    model_name: str = Field(..., min_length=1, max_length=128)
    dataset_version: Optional[str] = Field(default=None, max_length=64)
    dataset_version_id: Optional[str] = Field(default=None, max_length=36)
    training_type: str = Field(default="fine_tune", max_length=32)


class TrainingJobStatusUpdateRequest(BaseModel):
    status: str
    progress: Optional[float] = None
    error_message: Optional[str] = None
    checkpoint_path: Optional[str] = None
    accuracy_score: Optional[float] = None
    message: Optional[str] = None


class TrainingJobListResponse(BaseModel):
    success: bool = True
    jobs: list[TrainingJobItem] = Field(default_factory=list)


class TrainingJobDetailResponse(BaseModel):
    success: bool = True
    job: TrainingJobDetailItem


class TrainingJobCreateResponse(BaseModel):
    success: bool = True
    job_id: str
    status: str
    job: TrainingJobItem


class TrainingLogsResponse(BaseModel):
    success: bool = True
    job_id: str
    logs: str


class TrainingCheckpointItem(BaseModel):
    id: str
    training_job_id: str
    path: str
    step: int
    epoch: Optional[int] = None
    loss: Optional[float] = None
    created_at: Optional[str] = None


class TrainingCheckpointListResponse(BaseModel):
    success: bool = True
    checkpoints: list[TrainingCheckpointItem] = Field(default_factory=list)


class TrainingModelDownloadResponse(BaseModel):
    success: bool = True
    job_id: str
    download_url: str
    expires_in: int


def _job_duration_seconds(job: TrainingJob) -> float | None:
    if not job.started_at:
        return None
    start = job.started_at
    end = job.completed_at or datetime.now(timezone.utc)
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    return max(0.0, (end - start).total_seconds())


def job_to_item(job: TrainingJob) -> TrainingJobItem:
    return TrainingJobItem(
        id=job.id,
        job_id=job.job_id,
        dataset_count=job.dataset_count,
        dataset_version=job.dataset_version,
        dataset_version_id=getattr(job, "dataset_version_id", None),
        status=job.status.value,
        display_status=training_display_status(job.status.value),
        progress=job.progress,
        model_version=job.model_version,
        model_name=getattr(job, "model_name", None),
        training_type=getattr(job, "training_type", None),
        accuracy_score=job.accuracy_score,
        created_by=getattr(job, "created_by", None),
        checkpoint_path=getattr(job, "checkpoint_path", None),
        model_output_path=getattr(job, "output_model_path", None),
        current_step=getattr(job, "current_step", None),
        total_steps=getattr(job, "total_steps", None),
        current_epoch=getattr(job, "current_epoch", None),
        current_loss=getattr(job, "current_loss", None),
        gpu_config_id=getattr(job, "gpu_config_id", None),
        cloud_provider_id=getattr(job, "cloud_provider_id", None),
        gpu_catalog_id=getattr(job, "gpu_catalog_id", None),
        gpu_instance_id=getattr(job, "gpu_instance_id", None),
        provider=getattr(job, "provider", None),
        gpu_type=getattr(job, "gpu_type", None),
        estimated_cost_usd=getattr(job, "estimated_cost_usd", None),
        total_epochs=getattr(job, "total_epochs", None),
        estimated_completion_at=getattr(job, "estimated_completion_at", None),
        created_at=getattr(job, "created_at", None),
        started_at=job.started_at,
        completed_at=job.completed_at,
        error_message=job.error_message,
        failure_reason=getattr(job, "failure_reason", None),
        retry_count=getattr(job, "retry_count", None),
        last_error=getattr(job, "last_error", None),
        gpu_utilization_pct=getattr(job, "gpu_utilization_pct", None),
        memory_used_mb=getattr(job, "memory_used_mb", None),
        duration_seconds=_job_duration_seconds(job),
    )


def job_to_detail(job: TrainingJob) -> TrainingJobDetailItem:
    import json

    dataset_ids: list[str] = []
    if job.dataset_ids_json:
        try:
            dataset_ids = json.loads(job.dataset_ids_json)
        except json.JSONDecodeError:
            dataset_ids = []

    base = job_to_item(job).model_dump()
    return TrainingJobDetailItem(**base, training_logs=job.training_logs, dataset_ids=dataset_ids)
