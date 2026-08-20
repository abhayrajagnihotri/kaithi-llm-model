"""GPU server configuration — admin-managed remote or local GPU targets."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Enum, Float, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.database import Base


class GpuConnectionStatus(str, enum.Enum):
    UNKNOWN = "UNKNOWN"
    CONNECTED = "CONNECTED"
    DISCONNECTED = "DISCONNECTED"
    ERROR = "ERROR"


def _new_id() -> str:
    return str(uuid.uuid4())


class GpuConfiguration(Base):
    __tablename__ = "gpu_configurations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="local")
    host: Mapped[str] = mapped_column(String(256), nullable=False, default="localhost")
    port: Mapped[int] = mapped_column(Integer, nullable=False, default=22)
    ssh_username: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    ssh_password_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ssh_private_key_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    api_token_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    gpu_type: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    cuda_version: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    driver_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    memory_capacity_gb: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    available_vram_gb: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    gpu_utilization_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    connection_status: Mapped[GpuConnectionStatus] = mapped_column(
        Enum(GpuConnectionStatus, name="gpu_connection_status_enum", native_enum=True),
        nullable=False,
        default=GpuConnectionStatus.UNKNOWN,
    )
    last_validated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
