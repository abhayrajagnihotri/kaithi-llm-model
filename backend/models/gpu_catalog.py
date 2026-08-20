"""GPU catalog — available GPU configurations per cloud provider."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.database import Base


def _new_id() -> str:
    return str(uuid.uuid4())


# Compute instance categories. Drives Free Tier validation vs paid provisioning.
CATEGORY_CPU_FREE_TIER = "CPU_FREE_TIER"
CATEGORY_CPU_PAID = "CPU_PAID"
CATEGORY_GPU_PAID = "GPU_PAID"
GPU_CATALOG_CATEGORIES = frozenset(
    {CATEGORY_CPU_FREE_TIER, CATEGORY_CPU_PAID, CATEGORY_GPU_PAID}
)


class GpuCatalog(Base):
    __tablename__ = "gpu_catalog"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    provider_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cloud_providers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    gpu_name: Mapped[str] = mapped_column(String(128), nullable=False)
    instance_type: Mapped[str] = mapped_column(String(128), nullable=False)
    external_sku_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    vram_gb: Mapped[float] = mapped_column(Float, nullable=False)
    cpu_cores: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    ram_gb: Mapped[float] = mapped_column(Float, nullable=False, default=16.0)
    region: Mapped[str] = mapped_column(String(64), nullable=False)
    hourly_cost: Mapped[float] = mapped_column(Float, nullable=False)
    category: Mapped[str] = mapped_column(
        String(32), nullable=False, default=CATEGORY_GPU_PAID, index=True
    )
    free_tier_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    availability: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    metadata_json: Mapped[Optional[str]] = mapped_column(String(2048), nullable=True)
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
