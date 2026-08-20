"""Refresh AWS GPU catalog entries from static seed + configured region."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.cloud_provider import CloudProvider
from backend.models.gpu_catalog import GpuCatalog
from backend.services.cloud_provider_credentials import parse_configuration_blob
from backend.services.gpu.catalog_seed import DEFAULT_GPU_CATALOG

logger = logging.getLogger(__name__)


class AwsCatalogSyncService:
    """Upsert seeded AWS GPU instance types using the configured AWS region."""

    def sync(self, db: Session, *, provider_record: CloudProvider) -> dict[str, Any]:
        if provider_record.provider_name != "aws":
            raise ValueError("Catalog sync is only supported for AWS.")

        configuration = parse_configuration_blob(provider_record.configuration)
        region = (configuration.get("region") or "us-east-1").strip()
        synced_at = datetime.now(timezone.utc)
        entries = DEFAULT_GPU_CATALOG.get("aws", [])
        created = updated = 0

        for entry in entries:
            metadata = entry.get("metadata_json")
            if metadata is not None and not isinstance(metadata, str):
                metadata = json.dumps(metadata)
            elif metadata is None:
                metadata = json.dumps({"source": "aws_catalog_seed"})

            row = db.scalar(
                select(GpuCatalog).where(
                    GpuCatalog.provider_id == provider_record.id,
                    GpuCatalog.instance_type == entry["instance_type"],
                    GpuCatalog.region == region,
                )
            )
            category = entry.get("category", "GPU_PAID")
            free_tier_eligible = bool(entry.get("free_tier_eligible", False))
            if row is None:
                row = GpuCatalog(
                    provider_id=provider_record.id,
                    gpu_name=entry["gpu_name"],
                    instance_type=entry["instance_type"],
                    external_sku_id=entry["instance_type"],
                    vram_gb=entry["vram_gb"],
                    cpu_cores=entry["cpu_cores"],
                    ram_gb=entry["ram_gb"],
                    region=region,
                    hourly_cost=entry["hourly_cost"],
                    category=category,
                    free_tier_eligible=free_tier_eligible,
                    availability=True,
                    metadata_json=metadata,
                    last_synced_at=synced_at,
                )
                db.add(row)
                created += 1
            else:
                row.gpu_name = entry["gpu_name"]
                row.external_sku_id = entry["instance_type"]
                row.vram_gb = entry["vram_gb"]
                row.cpu_cores = entry["cpu_cores"]
                row.ram_gb = entry["ram_gb"]
                row.hourly_cost = entry["hourly_cost"]
                row.category = category
                row.free_tier_eligible = free_tier_eligible
                row.availability = True
                row.metadata_json = metadata
                row.last_synced_at = synced_at
                updated += 1

        db.commit()
        catalog_update_count = created + updated
        logger.info(
            "AWS GPU catalog sync complete provider=aws synced_at=%s region=%s catalog_update_count=%d",
            synced_at.isoformat(),
            region,
            catalog_update_count,
        )
        return {
            "status": "success",
            "provider": "aws",
            "synced_at": synced_at.isoformat(),
            "synced": catalog_update_count,
            "returned_gpu_count": len(entries),
            "catalog_update_count": catalog_update_count,
            "created": created,
            "updated": updated,
            "preserved_existing": False,
            "message": "AWS GPU catalog updated.",
        }
