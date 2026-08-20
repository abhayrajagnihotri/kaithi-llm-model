"""Refresh Google Cloud catalog entries from seed + live zone availability."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.gpu.services.gcp_api import GcpComputeClient
from backend.models.cloud_provider import CloudProvider
from backend.models.gpu_catalog import CATEGORY_GPU_PAID, GpuCatalog
from backend.services.cloud_provider_credentials import (
    decrypt_credentials_blob,
    parse_configuration_blob,
)
from backend.services.gpu.catalog_seed import DEFAULT_GPU_CATALOG

logger = logging.getLogger(__name__)


class GcpCatalogSyncService:
    """Upsert seeded GCP compute types and mark GPU availability from the live zone API."""

    def sync(self, db: Session, *, provider_record: CloudProvider) -> dict[str, Any]:
        if provider_record.provider_name != "google_cloud":
            raise ValueError("Catalog sync is only supported for Google Cloud.")

        credentials = decrypt_credentials_blob(provider_record.encrypted_credentials)
        configuration = parse_configuration_blob(provider_record.configuration)
        service_account_json = credentials.get("service_account_json", "")
        project_id = (configuration.get("project_id") or credentials.get("project_id") or "").strip()
        region = (configuration.get("region") or "us-central1").strip()
        zone = (configuration.get("zone") or f"{region}-a").strip()

        if not service_account_json or not project_id:
            raise ValueError("Google Cloud service account JSON and project ID are required.")

        client = GcpComputeClient(
            service_account_json=service_account_json,
            project_id=project_id,
            region=region,
            zone=zone,
        )
        validation = client.validate_connection()
        if not validation.get("ok"):
            raise ValueError(str(validation.get("message") or "Google Cloud credentials invalid."))

        available_accelerators = {
            item.get("name", "")
            for item in client.list_accelerator_types()
        }
        synced_at = datetime.now(timezone.utc)
        entries = DEFAULT_GPU_CATALOG.get("google_cloud", [])
        created = updated = unavailable = 0

        for entry in entries:
            metadata = entry.get("metadata_json")
            if metadata is not None and not isinstance(metadata, str):
                metadata = json.dumps(metadata)
            elif metadata is None:
                metadata = json.dumps({"source": "gcp_catalog_seed"})

            metadata_dict = json.loads(metadata) if isinstance(metadata, str) else {}
            accelerator_type = str(metadata_dict.get("accelerator_type") or "").strip()
            category = entry.get("category", CATEGORY_GPU_PAID)
            free_tier_eligible = bool(entry.get("free_tier_eligible", False))
            is_available = True
            if accelerator_type:
                is_available = accelerator_type in available_accelerators
            if not is_available:
                unavailable += 1

            row = db.scalar(
                select(GpuCatalog).where(
                    GpuCatalog.provider_id == provider_record.id,
                    GpuCatalog.instance_type == entry["instance_type"],
                    GpuCatalog.region == region,
                )
            )
            if row is None:
                row = GpuCatalog(
                    provider_id=provider_record.id,
                    gpu_name=entry["gpu_name"],
                    instance_type=entry["instance_type"],
                    external_sku_id=entry.get("external_sku_id") or entry["instance_type"],
                    vram_gb=entry["vram_gb"],
                    cpu_cores=entry["cpu_cores"],
                    ram_gb=entry["ram_gb"],
                    region=region,
                    hourly_cost=entry["hourly_cost"],
                    category=category,
                    free_tier_eligible=free_tier_eligible,
                    availability=is_available,
                    metadata_json=metadata,
                    last_synced_at=synced_at,
                )
                db.add(row)
                created += 1
            else:
                row.gpu_name = entry["gpu_name"]
                row.external_sku_id = entry.get("external_sku_id") or entry["instance_type"]
                row.vram_gb = entry["vram_gb"]
                row.cpu_cores = entry["cpu_cores"]
                row.ram_gb = entry["ram_gb"]
                row.hourly_cost = entry["hourly_cost"]
                row.category = category
                row.free_tier_eligible = free_tier_eligible
                row.availability = is_available
                row.metadata_json = metadata
                row.last_synced_at = synced_at
                updated += 1

        db.commit()
        catalog_update_count = created + updated
        message = "Google Cloud catalog updated."
        if unavailable:
            message += (
                f" {unavailable} GPU type(s) are unavailable in zone {zone} "
                "(check quota or try another zone)."
            )

        logger.info(
            "GCP catalog sync complete provider=google_cloud synced_at=%s zone=%s "
            "catalog_update_count=%d unavailable=%d",
            synced_at.isoformat(),
            zone,
            catalog_update_count,
            unavailable,
        )
        return {
            "status": "success",
            "provider": "google_cloud",
            "synced_at": synced_at.isoformat(),
            "synced": catalog_update_count,
            "returned_gpu_count": len(entries),
            "catalog_update_count": catalog_update_count,
            "created": created,
            "updated": updated,
            "unavailable": unavailable,
            "preserved_existing": False,
            "message": message,
            "zone": zone,
            "region": region,
        }
