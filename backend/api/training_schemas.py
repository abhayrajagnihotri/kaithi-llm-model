"""Pydantic schemas for training API responses."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from backend.models.training_job import TrainingJob


class TrainingJobItem(BaseModel):
    id: str
    job_id: str
    dataset_count: int
    dataset_version: str
    status: str
    progress: float
    model_version: str
    accuracy_score: Optional[float] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None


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
    job_created: bool
    job_id: Optional[str] = None
    message: str


def job_to_item(job: TrainingJob) -> TrainingJobItem:
    return TrainingJobItem(
        id=job.id,
        job_id=job.job_id,
        dataset_count=job.dataset_count,
        dataset_version=job.dataset_version,
        status=job.status.value,
        progress=job.progress,
        model_version=job.model_version,
        accuracy_score=job.accuracy_score,
        started_at=job.started_at,
        completed_at=job.completed_at,
        error_message=job.error_message,
    )
