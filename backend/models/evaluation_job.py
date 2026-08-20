"""Evaluation job ORM model — admin-triggered model evaluation only."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum, Float, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.database import Base


class EvaluationJobStatus(str, enum.Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class EvaluationReportStatus(str, enum.Enum):
    PASSED = "passed"
    NEEDS_REVIEW = "needs_review"


def _new_id() -> str:
    return str(uuid.uuid4())


class EvaluationJob(Base):
    __tablename__ = "evaluation_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    evaluation_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    model_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(128), nullable=False)
    evaluation_dataset: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_version_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    status: Mapped[EvaluationJobStatus] = mapped_column(
        Enum(EvaluationJobStatus, name="evaluation_job_status_enum", native_enum=True),
        nullable=False,
        default=EvaluationJobStatus.QUEUED,
        index=True,
    )
    progress: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    metrics_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    report_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    report_status: Mapped[Optional[EvaluationReportStatus]] = mapped_column(
        Enum(EvaluationReportStatus, name="evaluation_report_status_enum", native_enum=True),
        nullable=True,
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
