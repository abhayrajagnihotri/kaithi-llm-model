"""Sync DigitalOcean GPU sizes into the local gpu_catalog table."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.gpu.services.digitalocean_api import DigitalOceanApiClient, DigitalOceanSize
from backend.models.cloud_provider import CloudProvider
from backend.models.gpu_catalog import GpuCatalog
from backend.services.cloud_provider_credentials import (
    decrypt_credentials_blob,
    parse_configuration_blob,
)

logger = logging.getLogger(__name__)


def _regions_for_size(size: DigitalOceanSize, *, default_region: str) -> tuple[str, ...]:
    """DigitalOcean /v2/sizes often omits regions for GPU slugs; use configured region."""
    if size.regions:
        return size.regions
    region = (default_region or "").strip()
    return (region,) if region else ()


class DigitalOceanCatalogSyncService:
    """Fetch live GPU sizes from DigitalOcean and upsert gpu_catalog rows."""

    def sync(self, db: Session, *, provider_record: CloudProvider) -> dict[str, Any]:
        if provider_record.provider_name != "digitalocean":
            raise ValueError("Catalog sync is only supported for DigitalOcean.")

        credentials = decrypt_credentials_blob(provider_record.encrypted_credentials)
        api_token = credentials.get("api_token") or credentials.get("do_token") or ""
        client = DigitalOceanApiClient(api_token)

        validation = client.validate_token()
        if not validation.get("ok"):
            raise ValueError(str(validation.get("message") or "DigitalOcean credentials invalid."))

        gpu_sizes = client.list_gpu_sizes()
        synced_at = datetime.now(timezone.utc)
        provider_name = provider_record.provider_name
        configuration = parse_configuration_blob(provider_record.configuration)
        default_region = (configuration.get("region") or "").strip()

        if not gpu_sizes:
            preserved_count = db.scalar(
                select(func.count())
                .select_from(GpuCatalog)
                .where(
                    GpuCatalog.provider_id == provider_record.id,
                    GpuCatalog.availability.is_(True),
                )
            ) or 0
            logger.warning(
                "GPU catalog sync returned no GPU data provider=%s synced_at=%s "
                "returned_gpu_count=0 catalog_update_count=0 preserved_existing_count=%d",
                provider_name,
                synced_at.isoformat(),
                preserved_count,
            )
            return {
                "status": "warning",
                "provider": provider_name,
                "synced_at": synced_at.isoformat(),
                "synced": 0,
                "returned_gpu_count": 0,
                "catalog_update_count": 0,
                "preserved_existing": True,
                "message": "Provider returned no GPU catalog data. Existing catalog preserved.",
            }

        planned_keys: list[tuple[str, str]] = []
        for size in gpu_sizes:
            for region in _regions_for_size(size, default_region=default_region):
                planned_keys.append((size.slug, region))

        if not planned_keys:
            preserved_count = db.scalar(
                select(func.count())
                .select_from(GpuCatalog)
                .where(
                    GpuCatalog.provider_id == provider_record.id,
                    GpuCatalog.availability.is_(True),
                )
            ) or 0
            logger.warning(
                "GPU catalog sync could not map sizes to regions provider=%s synced_at=%s "
                "returned_gpu_count=%d catalog_update_count=0 preserved_existing_count=%d "
                "default_region=%r",
                provider_name,
                synced_at.isoformat(),
                len(gpu_sizes),
                preserved_count,
                default_region or None,
            )
            return {
                "status": "warning",
                "provider": provider_name,
                "synced_at": synced_at.isoformat(),
                "synced": 0,
                "returned_gpu_count": len(gpu_sizes),
                "catalog_update_count": 0,
                "preserved_existing": True,
                "message": (
                    "Provider returned GPU sizes without region data. "
                    "Configure a default region and sync again, or existing catalog was preserved."
                ),
            }

        seen_keys: set[tuple[str, str]] = set()
        created = updated = 0

        existing_rows = list(
            db.scalars(select(GpuCatalog).where(GpuCatalog.provider_id == provider_record.id))
        )
        for row in existing_rows:
            row.availability = False

        for size in gpu_sizes:
            for region in _regions_for_size(size, default_region=default_region):
                key = (size.slug, region)
                seen_keys.add(key)
                row = db.scalar(
                    select(GpuCatalog).where(
                        GpuCatalog.provider_id == provider_record.id,
                        GpuCatalog.external_sku_id == size.slug,
                        GpuCatalog.region == region,
                    )
                )
                metadata = {
                    "source": "digitalocean_api",
                    "description": size.description,
                    "disk_gb": size.disk_gb,
                }
                if row is None:
                    row = db.scalar(
                        select(GpuCatalog).where(
                            GpuCatalog.provider_id == provider_record.id,
                            GpuCatalog.instance_type == size.slug,
                            GpuCatalog.region == region,
                        )
                    )
                if row is None:
                    row = GpuCatalog(
                        provider_id=provider_record.id,
                        gpu_name=size.gpu_name,
                        instance_type=size.slug,
                        external_sku_id=size.slug,
                        vram_gb=size.vram_gb,
                        cpu_cores=max(size.vcpus, 1),
                        ram_gb=round(size.memory_mb / 1024.0, 2),
                        region=region,
                        hourly_cost=size.price_hourly,
                        availability=True,
                        metadata_json=json.dumps(metadata),
                        last_synced_at=synced_at,
                    )
                    db.add(row)
                    created += 1
                else:
                    row.gpu_name = size.gpu_name
                    row.instance_type = size.slug
                    row.external_sku_id = size.slug
                    row.vram_gb = size.vram_gb
                    row.cpu_cores = max(size.vcpus, 1)
                    row.ram_gb = round(size.memory_mb / 1024.0, 2)
                    row.hourly_cost = size.price_hourly
                    row.availability = True
                    row.metadata_json = json.dumps(metadata)
                    row.last_synced_at = synced_at
                    updated += 1

        db.commit()
        catalog_update_count = created + updated
        logger.info(
            "GPU catalog sync complete provider=%s synced_at=%s returned_gpu_count=%d "
            "catalog_update_count=%d",
            provider_name,
            synced_at.isoformat(),
            len(gpu_sizes),
            catalog_update_count,
        )
        return {
            "status": "success",
            "provider": provider_name,
            "synced_at": synced_at.isoformat(),
            "synced": catalog_update_count,
            "returned_gpu_count": len(gpu_sizes),
            "catalog_update_count": catalog_update_count,
            "gpu_size_count": len(gpu_sizes),
            "catalog_entries": len(seen_keys),
            "created": created,
            "updated": updated,
            "preserved_existing": False,
            "message": "GPU catalog updated.",
        }
