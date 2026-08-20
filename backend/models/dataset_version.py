"""Dataset version ORM model — versioned, training-ready dataset snapshots.

A DatasetVersion is an admin-managed, immutable snapshot built from approved
uploads. Each version owns its own train/validation/test JSONL files in object
storage and its own metadata (record counts, quality score, source uploads).
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum, Float, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.database import Base


class DatasetVersionStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    READY = "READY"
    ARCHIVED = "ARCHIVED"


def _new_id() -> str:
    return str(uuid.uuid4())


class DatasetVersion(Base):
    __tablename__ = "dataset_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)

    status: Mapped[DatasetVersionStatus] = mapped_column(
        Enum(DatasetVersionStatus, name="dataset_version_status_enum", native_enum=True),
        nullable=False,
        default=DatasetVersionStatus.DRAFT,
        index=True,
    )

    # Source uploads (JSON list of Dataset ids) that fed this version.
    source_upload_ids_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    total_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quality_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Object-storage locations.
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    train_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    validation_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    test_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    train_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    validation_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    test_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    created_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
