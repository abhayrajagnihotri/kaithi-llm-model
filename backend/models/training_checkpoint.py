"""Training checkpoint records — S3/Spaces paths per training step."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.database import Base


def _new_id() -> str:
    return str(uuid.uuid4())


class TrainingCheckpoint(Base):
    __tablename__ = "training_checkpoints"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    training_job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("training_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    path: Mapped[str] = mapped_column(Text, nullable=False)
    step: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    epoch: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    loss: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
