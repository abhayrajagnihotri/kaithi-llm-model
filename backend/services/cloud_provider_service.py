"""Cloud provider and GPU catalog management."""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.cloud_provider import CloudProvider, CloudProviderStatus
from backend.models.gpu_catalog import (
    CATEGORY_CPU_FREE_TIER,
    CATEGORY_CPU_PAID,
    CATEGORY_GPU_PAID,
    GpuCatalog,
)
from backend.models.gpu_instance import GpuInstanceRecord, GpuInstanceStatus
from backend.services.cloud_provider_credentials import (
    decrypt_credentials_blob,
    merge_provider_payload,
    parse_configuration_blob,
    provider_record_is_configured,
    validate_provider_payload,
)
from backend.services.credential_encryption import encrypt_secret
from backend.services.gpu.catalog_seed import DEFAULT_GPU_CATALOG

logger = logging.getLogger(__name__)


def normalize_catalog_provider_filter(provider_name: str | None) -> str | None:
    """Return provider slug for DB filtering, or None for all providers."""
    if not provider_name:
        return None
    name = provider_name.strip().lower().replace("-", "_")
    if name in {"", "all", "*"}:
        return None
    if name in {"gcp", "google", "googlecloud"}:
        return "google_cloud"
    return name


def normalize_compute_type_filter(compute_type: str | None) -> list[str] | None:
    """Map a UI compute-type selection onto the catalog categories to show.

    Returns ``None`` (no category filter) for "all"/empty so existing callers
    keep their current behaviour.
    """
    if not compute_type:
        return None
    value = compute_type.strip().lower().replace("-", "_")
    if value in {"", "all", "*"}:
        return None
    if value in {"cpu_free_tier", "free_tier", "free_tier_cpu", "cpu_free"}:
        return [CATEGORY_CPU_FREE_TIER]
    if value in {"gpu", "gpu_compute", "gpu_paid"}:
        return [CATEGORY_GPU_PAID]
    if value in {"cpu", "cpu_paid"}:
        return [CATEGORY_CPU_FREE_TIER, CATEGORY_CPU_PAID]
    # Allow passing an explicit category value through unchanged.
    upper = compute_type.strip().upper()
    if upper in {CATEGORY_CPU_FREE_TIER, CATEGORY_CPU_PAID, CATEGORY_GPU_PAID}:
        return [upper]
    return None


class CloudProviderService:
    def ensure_providers(self, db: Session) -> list[CloudProvider]:
        """Seed default cloud provider records if missing."""
        providers = []
        for name in ("local", "aws", "runpod", "digitalocean", "google_cloud"):
            record = db.scalar(
                select(CloudProvider).where(CloudProvider.provider_name == name)
            )
            if record is None:
                record = CloudProvider(
                    provider_name=name,
                    status=CloudProviderStatus.INACTIVE,
                )
                db.add(record)
                db.flush()
                self._seed_catalog(db, record)
            else:
                self._reconcile_catalog_seed(db, record)
            providers.append(record)
        db.commit()
        return providers

    def _seed_catalog(self, db: Session, provider: CloudProvider) -> None:
        entries = DEFAULT_GPU_CATALOG.get(provider.provider_name, [])
        for entry in entries:
            catalog = GpuCatalog(
                provider_id=provider.id,
                gpu_name=entry["gpu_name"],
                instance_type=entry["instance_type"],
                vram_gb=entry["vram_gb"],
                cpu_cores=entry["cpu_cores"],
                ram_gb=entry["ram_gb"],
                region=entry["region"],
                hourly_cost=entry["hourly_cost"],
                category=entry.get("category", CATEGORY_GPU_PAID),
                free_tier_eligible=bool(entry.get("free_tier_eligible", False)),
                metadata_json=entry.get("metadata_json"),
            )
            db.add(catalog)

    def _reconcile_catalog_seed(self, db: Session, provider: CloudProvider) -> None:
        """Insert catalog seed rows that are missing after a seed update."""
        entries = DEFAULT_GPU_CATALOG.get(provider.provider_name, [])
        for entry in entries:
            exists = db.scalar(
                select(GpuCatalog.id).where(
                    GpuCatalog.provider_id == provider.id,
                    GpuCatalog.instance_type == entry["instance_type"],
                    GpuCatalog.region == entry["region"],
                )
            )
            if exists is not None:
                continue
            db.add(
                GpuCatalog(
                    provider_id=provider.id,
                    gpu_name=entry["gpu_name"],
                    instance_type=entry["instance_type"],
                    external_sku_id=entry.get("external_sku_id") or entry["instance_type"],
                    vram_gb=entry["vram_gb"],
                    cpu_cores=entry["cpu_cores"],
                    ram_gb=entry["ram_gb"],
                    region=entry["region"],
                    hourly_cost=entry["hourly_cost"],
                    category=entry.get("category", CATEGORY_GPU_PAID),
                    free_tier_eligible=bool(entry.get("free_tier_eligible", False)),
                    metadata_json=entry.get("metadata_json"),
                )
            )

    def list_providers(self, db: Session) -> list[dict[str, Any]]:
        self.ensure_providers(db)
        records = list(db.scalars(select(CloudProvider).order_by(CloudProvider.provider_name)))
        result = []
        for record in records:
            configured = provider_record_is_configured(
                record.provider_name,
                encrypted_credentials=record.encrypted_credentials,
                configuration_raw=record.configuration,
            )
            result.append(self._provider_to_dict(record, configured=configured))
        return result

    def upsert_provider_credentials(
        self,
        db: Session,
        *,
        provider_name: str,
        credentials: dict[str, str],
        configuration: dict[str, str] | None = None,
    ) -> CloudProvider:
        self.ensure_providers(db)
        record = db.scalar(
            select(CloudProvider).where(CloudProvider.provider_name == provider_name.lower())
        )
        if record is None:
            raise ValueError(f"Unknown provider: {provider_name}")

        existing_credentials = decrypt_credentials_blob(record.encrypted_credentials)
        existing_configuration = parse_configuration_blob(record.configuration)

        merged_credentials, merged_configuration = merge_provider_payload(
            provider_name=provider_name,
            existing_credentials=existing_credentials,
            existing_configuration=existing_configuration,
            incoming_credentials=credentials,
            incoming_configuration=configuration,
        )

        validate_provider_payload(
            provider_name.lower(),
            merged_credentials,
            merged_configuration,
        )

        record.encrypted_credentials = encrypt_secret(json.dumps(merged_credentials))
        record.configuration = json.dumps(merged_configuration)
        record.status = CloudProviderStatus.ACTIVE
        db.commit()
        db.refresh(record)
        return record

    def list_gpu_catalog(
        self,
        db: Session,
        *,
        provider_name: str | None = None,
        compute_type: str | None = None,
    ) -> list[dict[str, Any]]:
        self.ensure_providers(db)
        provider_filter = normalize_catalog_provider_filter(provider_name)
        category_filter = normalize_compute_type_filter(compute_type)
        query = select(GpuCatalog, CloudProvider).join(
            CloudProvider, GpuCatalog.provider_id == CloudProvider.id
        )
        if provider_filter:
            query = query.where(CloudProvider.provider_name == provider_filter)
        if category_filter:
            query = query.where(GpuCatalog.category.in_(category_filter))
        query = query.where(GpuCatalog.availability.is_(True)).order_by(
            CloudProvider.provider_name, GpuCatalog.hourly_cost
        )

        rows = db.execute(query).all()
        return [self._catalog_to_dict(catalog, provider) for catalog, provider in rows]

    def list_gpu_pricing(
        self,
        db: Session,
        *,
        provider_name: str | None = None,
        compute_type: str | None = None,
    ) -> list[dict[str, Any]]:
        return [
            self._pricing_to_dict(entry)
            for entry in self.list_gpu_catalog(
                db, provider_name=provider_name, compute_type=compute_type
            )
        ]

    def get_catalog_entry(self, db: Session, catalog_id: str) -> GpuCatalog | None:
        return db.get(GpuCatalog, catalog_id)

    def estimate_training_cost(
        self,
        catalog: GpuCatalog,
        *,
        epochs: int = 3,
        hours_per_epoch: float = 1.5,
    ) -> float:
        estimated_hours = max(epochs * hours_per_epoch, 0.5)
        return round(catalog.hourly_cost * estimated_hours, 2)

    def list_active_instances(self, db: Session) -> list[dict[str, Any]]:
        records = list(
            db.scalars(
                select(GpuInstanceRecord)
                .where(GpuInstanceRecord.status != GpuInstanceStatus.TERMINATED)
                .order_by(GpuInstanceRecord.created_at.desc())
            )
        )
        return [self._instance_to_dict(record) for record in records]

    def create_instance_record(
        self,
        db: Session,
        *,
        provider: str,
        provider_id: str | None,
        catalog_id: str | None,
        instance_id: str,
        gpu_type: str,
        region: str | None,
        hourly_cost: float | None,
        training_job_id: str,
    ) -> GpuInstanceRecord:
        record = GpuInstanceRecord(
            provider=provider,
            provider_id=provider_id,
            catalog_id=catalog_id,
            instance_id=instance_id,
            gpu_type=gpu_type,
            region=region,
            hourly_cost=hourly_cost,
            status=GpuInstanceStatus.CREATING,
            training_job_id=training_job_id,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record

    def update_instance_record(
        self,
        db: Session,
        record: GpuInstanceRecord,
        **fields: Any,
    ) -> GpuInstanceRecord:
        for key, value in fields.items():
            if hasattr(record, key):
                setattr(record, key, value)
        db.commit()
        db.refresh(record)
        return record

    def get_provider_record(self, db: Session, provider_id: str) -> CloudProvider | None:
        return db.get(CloudProvider, provider_id)

    def get_provider_by_name(self, db: Session, provider_name: str) -> CloudProvider | None:
        self.ensure_providers(db)
        return db.scalar(
            select(CloudProvider).where(CloudProvider.provider_name == provider_name.lower())
        )

    @staticmethod
    def _provider_to_dict(record: CloudProvider, *, configured: bool) -> dict[str, Any]:
        config: dict = {}
        if record.configuration:
            try:
                config = json.loads(record.configuration)
            except json.JSONDecodeError:
                config = {}
        return {
            "id": record.id,
            "provider_name": record.provider_name,
            "status": record.status.value,
            "configured": configured,
            "configuration": config,
            "created_at": record.created_at.isoformat() if record.created_at else None,
        }

    @staticmethod
    def _catalog_to_dict(catalog: GpuCatalog, provider: CloudProvider) -> dict[str, Any]:
        metadata: dict = {}
        if catalog.metadata_json:
            try:
                metadata = json.loads(catalog.metadata_json)
            except json.JSONDecodeError:
                metadata = {}
        return {
            "id": catalog.id,
            "provider_id": catalog.provider_id,
            "provider_name": provider.provider_name,
            "gpu_name": catalog.gpu_name,
            "instance_type": catalog.instance_type,
            "external_sku_id": catalog.external_sku_id,
            "vram_gb": catalog.vram_gb,
            "cpu_cores": catalog.cpu_cores,
            "ram_gb": catalog.ram_gb,
            "region": catalog.region,
            "hourly_cost": catalog.hourly_cost,
            "category": catalog.category,
            "free_tier_eligible": catalog.free_tier_eligible,
            "availability": catalog.availability,
            "last_synced_at": catalog.last_synced_at.isoformat() if catalog.last_synced_at else None,
            "metadata": metadata,
        }

    @staticmethod
    def _pricing_to_dict(catalog_entry: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": catalog_entry["id"],
            "provider_id": catalog_entry["provider_id"],
            "provider_name": catalog_entry["provider_name"],
            "gpu_name": catalog_entry["gpu_name"],
            "instance_type": catalog_entry["instance_type"],
            "region": catalog_entry["region"],
            "hourly_cost": catalog_entry["hourly_cost"],
            "category": catalog_entry["category"],
            "free_tier_eligible": catalog_entry["free_tier_eligible"],
            "availability": catalog_entry["availability"],
            "last_synced_at": catalog_entry.get("last_synced_at"),
        }

    @staticmethod
    def _instance_to_dict(record: GpuInstanceRecord) -> dict[str, Any]:
        gpu_details: dict = {}
        if record.gpu_details_json:
            try:
                gpu_details = json.loads(record.gpu_details_json)
            except json.JSONDecodeError:
                gpu_details = {}
        return {
            "id": record.id,
            "provider": record.provider,
            "instance_id": record.instance_id,
            "gpu_type": record.gpu_type,
            "ip_address": record.ip_address,
            "region": record.region,
            "hourly_cost": record.hourly_cost,
            "status": record.status.value,
            "gpu_details": gpu_details,
            "training_job_id": record.training_job_id,
            "error_message": record.error_message,
            "created_at": record.created_at.isoformat() if record.created_at else None,
            "terminated_at": record.terminated_at.isoformat() if record.terminated_at else None,
        }
