"""Registered model versions after successful training."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum, Float, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.database import Base


class ModelRegistryStatus(str, enum.Enum):
    PRODUCTION = "PRODUCTION"  # legacy alias for DEPLOYED
    STAGING = "STAGING"
    ARCHIVED = "ARCHIVED"
    TRAINED = "TRAINED"
    EVALUATION_PENDING = "EVALUATION_PENDING"
    EVALUATION_RUNNING = "EVALUATION_RUNNING"
    EVALUATION_COMPLETED = "EVALUATION_COMPLETED"
    APPROVED = "APPROVED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    DEPLOYED = "DEPLOYED"


ACTIVE_DEPLOYED_STATUSES = {
    ModelRegistryStatus.DEPLOYED,
    ModelRegistryStatus.PRODUCTION,
}


def _new_id() -> str:
    return str(uuid.uuid4())


class ModelRegistry(Base):
    __tablename__ = "model_registry"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    accuracy: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    training_job_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    dataset_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    base_model: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    training_status: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    checkpoint_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    gpu_used: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    training_logs: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    deployment_status: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    evaluation_report_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[ModelRegistryStatus] = mapped_column(
        Enum(ModelRegistryStatus, name="model_registry_status_enum", native_enum=True),
        nullable=False,
        default=ModelRegistryStatus.STAGING,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    deployed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
