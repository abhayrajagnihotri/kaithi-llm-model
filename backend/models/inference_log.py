"""Inference request audit log."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum, Float, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.database import Base


class InferenceStatus(str, enum.Enum):
    SUCCESS = "success"
    ERROR = "error"


def _new_id() -> str:
    return str(uuid.uuid4())


class InferenceLog(Base):
    __tablename__ = "inference_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    user_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    model_registry_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    input_length: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_length: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[InferenceStatus] = mapped_column(
        Enum(InferenceStatus, name="inference_status_enum", native_enum=True),
        nullable=False,
        index=True,
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    response_time_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
