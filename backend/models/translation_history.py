"""User translation history for AI Translate dashboard."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.database import Base


class TranslationInputType(str, enum.Enum):
    IMAGE = "IMAGE"
    TEXT = "TEXT"
    BOTH = "BOTH"


def _new_id() -> str:
    return str(uuid.uuid4())


class TranslationHistory(Base):
    __tablename__ = "translation_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    input_type: Mapped[TranslationInputType] = mapped_column(
        Enum(TranslationInputType, name="translation_input_type_enum", native_enum=True),
        nullable=False,
        index=True,
    )
    kaithi_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ocr_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    hindi_text: Mapped[str] = mapped_column(Text, nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
