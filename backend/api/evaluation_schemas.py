"""Evaluation API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from backend.models.evaluation_job import EvaluationJob
from backend.models.model_registry import ModelRegistry
from backend.services.evaluation_job_service import EvaluationJobService


class EvaluationStartRequest(BaseModel):
    model_version: str = Field(..., min_length=1)
    evaluation_dataset: str = Field(..., min_length=1)


class EvaluationStartResponse(BaseModel):
    evaluation_id: str
    status: str
    message: str = "Evaluation job created and queued."


class EvaluationJobItem(BaseModel):
    id: str
    evaluation_id: str
    model_id: str
    model_version: str
    evaluation_dataset: str
    status: str
    progress: float
    report_status: Optional[str] = None
    report_path: Optional[str] = None
    metrics: Optional[dict] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    created_at: datetime


class EvaluationJobListResponse(BaseModel):
    success: bool = True
    jobs: list[EvaluationJobItem] = Field(default_factory=list)


class EvaluationJobDetailResponse(BaseModel):
    success: bool = True
    job: EvaluationJobItem


class EvaluableModelItem(BaseModel):
    id: str
    model_name: str
    version: str
    path: str
    accuracy: float
    status: str
    evaluation_report_path: Optional[str] = None
    created_at: datetime


class EvaluableModelListResponse(BaseModel):
    success: bool = True
    models: list[EvaluableModelItem] = Field(default_factory=list)


def job_to_item(job: EvaluationJob) -> EvaluationJobItem:
    return EvaluationJobItem(
        id=job.id,
        evaluation_id=job.evaluation_id,
        model_id=job.model_id,
        model_version=job.model_version,
        evaluation_dataset=job.evaluation_dataset,
        status=job.status.value,
        progress=job.progress,
        report_status=job.report_status.value if job.report_status else None,
        report_path=job.report_path,
        metrics=EvaluationJobService.metrics_dict(job),
        started_at=job.started_at,
        completed_at=job.completed_at,
        error_message=job.error_message,
        created_at=job.created_at,
    )


def model_to_item(model: ModelRegistry) -> EvaluableModelItem:
    return EvaluableModelItem(
        id=model.id,
        model_name=model.model_name,
        version=model.version,
        path=model.path,
        accuracy=model.accuracy,
        status=model.status.value,
        evaluation_report_path=model.evaluation_report_path,
        created_at=model.created_at,
    )
