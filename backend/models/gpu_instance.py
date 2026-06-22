"""Provisioned GPU instance tracking."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum, Float, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.database import Base


class GpuInstanceStatus(str, enum.Enum):
    CREATING = "CREATING"
    READY = "READY"
    TRAINING = "TRAINING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    TERMINATED = "TERMINATED"


def _new_id() -> str:
    return str(uuid.uuid4())


class GpuInstanceRecord(Base):
    __tablename__ = "gpu_instances"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    provider_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("cloud_providers.id", ondelete="SET NULL"), nullable=True
    )
    catalog_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("gpu_catalog.id", ondelete="SET NULL"), nullable=True
    )
    instance_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    gpu_type: Mapped[str] = mapped_column(String(128), nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    region: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    hourly_cost: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status: Mapped[GpuInstanceStatus] = mapped_column(
        Enum(GpuInstanceStatus, name="gpu_instance_status_enum", native_enum=True),
        nullable=False,
        default=GpuInstanceStatus.CREATING,
        index=True,
    )
    gpu_details_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    training_job_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    terminated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
