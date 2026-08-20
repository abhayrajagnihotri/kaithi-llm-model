"""Time-series GPU metrics samples for a provisioned instance."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.database import Base


def _new_id() -> str:
    return str(uuid.uuid4())


class GpuUsageLog(Base):
    __tablename__ = "gpu_usage_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    gpu_instance_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("gpu_instances.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Snapshot of metrics (utilization, memory, temperature, etc.) serialised as JSON.
    metrics_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
