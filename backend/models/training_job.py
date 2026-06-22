"""Training job ORM model for automated fine-tuning pipeline."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum, Float, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.database import Base


class TrainingJobStatus(str, enum.Enum):
    # Lifecycle: CREATED(queued) -> DATASET_PREPARATION -> LOADING_MODEL
    #            -> TRAINING_RUNNING -> EVALUATION -> COMPLETED.
    # Terminal: FAILED / CANCELLED.
    CREATED = "CREATED"
    DATASET_PREPARATION = "DATASET_PREPARATION"
    LOADING_MODEL = "LOADING_MODEL"
    TRAINING_RUNNING = "TRAINING_RUNNING"
    PAUSED = "PAUSED"
    EVALUATION = "EVALUATION"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


ACTIVE_TRAINING_STATUSES = {
    TrainingJobStatus.CREATED,
    TrainingJobStatus.DATASET_PREPARATION,
    TrainingJobStatus.LOADING_MODEL,
    TrainingJobStatus.TRAINING_RUNNING,
    TrainingJobStatus.PAUSED,
    TrainingJobStatus.EVALUATION,
}

TERMINAL_TRAINING_STATUSES = {
    TrainingJobStatus.COMPLETED,
    TrainingJobStatus.FAILED,
    TrainingJobStatus.CANCELLED,
}


def _new_id() -> str:
    return str(uuid.uuid4())


class TrainingJob(Base):
    __tablename__ = "training_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    job_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    dataset_count: Mapped[int] = mapped_column(Integer, nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[TrainingJobStatus] = mapped_column(
        Enum(TrainingJobStatus, name="training_job_status_enum", native_enum=True),
        nullable=False,
        default=TrainingJobStatus.CREATED,
        index=True,
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    training_logs: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False, default="1.0.0")

    # Foundation fields for explicit (admin-created) training jobs.
    model_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    training_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="fine_tune", server_default="fine_tune"
    )
    checkpoint_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    dataset_version_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    training_config_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    current_step: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    total_steps: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    accuracy_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    progress: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    dataset_snapshot_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    dataset_ids_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    output_model_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evaluation_report_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    gpu_config_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    current_epoch: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    current_loss: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    estimated_completion_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    paused_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
