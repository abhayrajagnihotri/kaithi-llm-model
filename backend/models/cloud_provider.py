"""Cloud GPU provider credentials and configuration."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.database import Base


class CloudProviderStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    ERROR = "ERROR"


def _new_id() -> str:
    return str(uuid.uuid4())


class CloudProvider(Base):
    __tablename__ = "cloud_providers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    encrypted_credentials: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    configuration: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[CloudProviderStatus] = mapped_column(
        Enum(CloudProviderStatus, name="cloud_provider_status_enum", native_enum=True),
        nullable=False,
        default=CloudProviderStatus.INACTIVE,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
