"""Dataset and training job ORM models."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, DateTime, Enum, Float, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.database import Base


class DatasetStatus(str, enum.Enum):
    UPLOADED = "UPLOADED"
    PROCESSING = "PROCESSING"
    READY_FOR_TRAINING = "READY_FOR_TRAINING"
    FAILED = "FAILED"
    USED_FOR_TRAINING = "USED_FOR_TRAINING"


class ProcessingStatus(str, enum.Enum):
    """Lifecycle of the dataset processing pipeline (for dashboard queue)."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ValidationStatus(str, enum.Enum):
    VALID = "valid"
    INVALID = "invalid"


class UploadStatus(str, enum.Enum):
    """Outcome of the full upload + processing pipeline."""

    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


def _new_id() -> str:
    return str(uuid.uuid4())


class Dataset(Base):
    __tablename__ = "datasets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    file_name: Mapped[str] = mapped_column(String(512), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    file_url: Mapped[str] = mapped_column(Text, nullable=False)
    file_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    language: Mapped[str] = mapped_column(String(32), nullable=False, default="kaithi")
    status: Mapped[DatasetStatus] = mapped_column(
        Enum(DatasetStatus, name="dataset_status_enum", native_enum=True),
        nullable=False,
        default=DatasetStatus.UPLOADED,
        index=True,
    )
    validation_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    upload_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=UploadStatus.PENDING.value,
        server_default=UploadStatus.PENDING.value,
        index=True,
    )
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    storage_provider: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Processing pipeline tracking fields.
    processing_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pending",
        server_default="pending",
        index=True,
    )
    validation_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    quality_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    processed_file_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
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
