"""Sync DigitalOcean GPU sizes into the local gpu_catalog table."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.gpu.services.digitalocean_api import DigitalOceanApiClient
from backend.models.cloud_provider import CloudProvider
from backend.models.gpu_catalog import GpuCatalog
from backend.services.cloud_provider_credentials import decrypt_credentials_blob

logger = logging.getLogger(__name__)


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
        seen_keys: set[tuple[str, str]] = set()
        created = updated = 0

        existing_rows = list(
            db.scalars(select(GpuCatalog).where(GpuCatalog.provider_id == provider_record.id))
        )
        for row in existing_rows:
            row.availability = False

        for size in gpu_sizes:
            for region in size.regions:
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
        logger.info(
            "DigitalOcean GPU catalog sync complete created=%d updated=%d sizes=%d",
            created,
            updated,
            len(gpu_sizes),
        )
        return {
            "provider": "digitalocean",
            "synced_at": synced_at.isoformat(),
            "gpu_size_count": len(gpu_sizes),
            "catalog_entries": len(seen_keys),
            "created": created,
            "updated": updated,
        }
