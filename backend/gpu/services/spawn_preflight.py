"""Pre-flight validation before GPU pool spawn."""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.gpu.providers.factory import create_provider
from backend.gpu.services.digitalocean_api import DigitalOceanApiClient
from backend.gpu.services.gcp_api import GcpComputeClient
from backend.gpu.domain import GpuProviderError
from backend.gpu.services.gpu_manager import GpuManagerError
from backend.models.cloud_provider import CloudProvider
from backend.models.gpu_catalog import GpuCatalog
from backend.services.cloud_provider_credentials import (
    decrypt_credentials_blob,
    parse_configuration_blob,
    provider_record_is_configured,
)

logger = logging.getLogger(__name__)


def validate_gpu_spawn(
    db: Session,
    *,
    provider_name: str,
    catalog_id: str | None = None,
    instance_type: str | None = None,
    region: str | None = None,
) -> None:
    """Raise GpuManagerError when spawn prerequisites are not met."""
    name = provider_name.strip().lower()
    provider_record = db.scalar(
        select(CloudProvider).where(CloudProvider.provider_name == name)
    )
    if provider_record is None:
        raise GpuManagerError(f"Cloud provider '{name}' is not registered.")

    if not provider_record_is_configured(
        name,
        encrypted_credentials=provider_record.encrypted_credentials,
        configuration_raw=provider_record.configuration,
    ):
        if name == "digitalocean":
            raise GpuManagerError(
                "DigitalOcean credentials not configured. "
                "Save API token, SSH private key, SSH key ID, and region in the admin GPU page."
            )
        raise GpuManagerError(f"{name} credentials not configured.")

    if name == "digitalocean":
        _validate_digitalocean_spawn(
            db,
            provider_record=provider_record,
            catalog_id=catalog_id,
            instance_type=instance_type,
            region=region,
        )
        return

    if name == "google_cloud":
        _validate_google_cloud_spawn(
            db,
            provider_record=provider_record,
            catalog_id=catalog_id,
            instance_type=instance_type,
            region=region,
        )
        return

    driver = create_provider(name, cloud_provider_record=provider_record)
    result = driver.validate_connection()
    if not result.get("ok"):
        raise GpuManagerError(str(result.get("message") or f"{name} credentials invalid."))


def _validate_digitalocean_spawn(
    db: Session,
    *,
    provider_record: CloudProvider,
    catalog_id: str | None,
    instance_type: str | None,
    region: str | None,
) -> None:
    credentials = decrypt_credentials_blob(provider_record.encrypted_credentials)
    configuration = parse_configuration_blob(provider_record.configuration)
    api_token = credentials.get("api_token") or credentials.get("do_token") or ""
    ssh_key_id = (configuration.get("ssh_key_id") or "").strip()

    client = DigitalOceanApiClient(api_token)
    try:
        validation = client.validate_token()
    except GpuProviderError:
        raise GpuManagerError("DigitalOcean credentials invalid.") from None
    if not validation.get("ok"):
        raise GpuManagerError("DigitalOcean credentials invalid.")

    catalog: GpuCatalog | None = None
    if catalog_id:
        catalog = db.get(GpuCatalog, catalog_id)
        if catalog is None:
            raise GpuManagerError("GPU catalog entry not found.")
        if catalog.provider_id != provider_record.id:
            raise GpuManagerError("GPU catalog entry does not belong to DigitalOcean.")

    size_slug = (instance_type or (catalog.instance_type if catalog else "") or "").strip()
    configured_region = (configuration.get("region") or "").strip()
    target_region = (
        region
        or (catalog.region if catalog else "")
        or configured_region
        or ""
    ).strip()

    logger.info(
        "DO spawn pre-flight start catalog_id=%s size_slug=%s target_region=%s configured_region=%s",
        catalog_id,
        size_slug,
        target_region,
        configured_region,
    )

    if not size_slug:
        raise GpuManagerError("GPU SKU (catalog entry or instance type) is required.")

    if catalog is not None:
        if not catalog.availability:
            raise GpuManagerError("Selected GPU catalog entry is not available.")
        size_slug = catalog.external_sku_id or catalog.instance_type
        target_region = catalog.region

    live_size = client.get_size(size_slug)
    if live_size is None:
        raise GpuManagerError(f"GPU SKU '{size_slug}' was not found in DigitalOcean.")

    if not target_region:
        raise GpuManagerError("Region is required for DigitalOcean GPU creation.")

    region_available = client.size_available_in_region(
        size_slug,
        target_region,
        default_region=configured_region,
    )
    logger.info(
        "DO spawn region check size_slug=%s target_region=%s api_regions=%s "
        "configured_region=%s available=%s",
        size_slug,
        target_region,
        list(live_size.regions),
        configured_region,
        region_available,
    )
    if not region_available:
        raise GpuManagerError("GPU size not available in selected region.")

    if not ssh_key_id:
        raise GpuManagerError("SSH key ID is required in DigitalOcean provider configuration.")

    if not client.ssh_key_exists(ssh_key_id):
        raise GpuManagerError("SSH key not found in DigitalOcean account.")

    logger.info(
        "DigitalOcean spawn pre-flight passed sku=%s region=%s ssh_key=%s",
        size_slug,
        target_region,
        ssh_key_id,
    )


def _validate_google_cloud_spawn(
    db: Session,
    *,
    provider_record: CloudProvider,
    catalog_id: str | None,
    instance_type: str | None,
    region: str | None,
) -> None:
    credentials = decrypt_credentials_blob(provider_record.encrypted_credentials)
    configuration = parse_configuration_blob(provider_record.configuration)
    service_account_json = credentials.get("service_account_json", "")
    project_id = (configuration.get("project_id") or credentials.get("project_id") or "").strip()
    configured_region = (configuration.get("region") or "us-central1").strip()
    configured_zone = (configuration.get("zone") or f"{configured_region}-a").strip()

    if not service_account_json or not project_id:
        raise GpuManagerError(
            "Google Cloud credentials not configured. "
            "Save service account JSON, project ID, region, and zone in the admin GPU page."
        )

    catalog: GpuCatalog | None = None
    if catalog_id:
        catalog = db.get(GpuCatalog, catalog_id)
        if catalog is None:
            raise GpuManagerError("GPU catalog entry not found.")
        if catalog.provider_id != provider_record.id:
            raise GpuManagerError("GPU catalog entry does not belong to Google Cloud.")
        if not catalog.availability:
            raise GpuManagerError("Selected GPU catalog entry is not available.")

    target_zone = configured_zone
    metadata: dict[str, Any] = {}
    if catalog is not None:
        if catalog.metadata_json:
            try:
                parsed = json.loads(catalog.metadata_json)
                if isinstance(parsed, dict):
                    metadata = parsed
            except json.JSONDecodeError:
                metadata = {}
        target_zone = str(metadata.get("zone") or catalog.region or configured_zone).strip()
        instance_type = catalog.instance_type

    machine_type = (instance_type or "").strip()
    if not machine_type:
        raise GpuManagerError("GPU machine type (catalog entry or instance type) is required.")

    client = GcpComputeClient(
        service_account_json=service_account_json,
        project_id=project_id,
        region=configured_region,
        zone=target_zone,
    )
    validation = client.validate_connection()
    if not validation.get("ok"):
        raise GpuManagerError(str(validation.get("message") or "Google Cloud credentials invalid."))

    accelerator_type = str(metadata.get("accelerator_type") or "").strip()
    if accelerator_type and not client.accelerator_available(accelerator_type):
        raise GpuManagerError(
            f"GPU accelerator '{accelerator_type}' is not available in zone {target_zone}."
        )

    quota_warning = client.check_gpu_quota_warning()
    if quota_warning:
        raise GpuManagerError(quota_warning)

    if region and region.strip() and region.strip() not in {configured_region, target_zone}:
        raise GpuManagerError("Selected region/zone is not supported for Google Cloud GPU creation.")

    logger.info(
        "Google Cloud spawn pre-flight passed machine_type=%s zone=%s accelerator=%s",
        machine_type,
        target_zone,
        accelerator_type or "built-in",
    )


def validate_digitalocean_ssh_key(db: Session) -> dict[str, Any]:
    provider_record = db.scalar(
        select(CloudProvider).where(CloudProvider.provider_name == "digitalocean")
    )
    if provider_record is None:
        raise ValueError("DigitalOcean provider is not registered.")

    if not provider_record_is_configured(
        "digitalocean",
        encrypted_credentials=provider_record.encrypted_credentials,
        configuration_raw=provider_record.configuration,
    ):
        return {"ok": False, "message": "DigitalOcean credentials not configured.", "details": {}}

    credentials = decrypt_credentials_blob(provider_record.encrypted_credentials)
    configuration = parse_configuration_blob(provider_record.configuration)
    api_token = credentials.get("api_token") or credentials.get("do_token") or ""
    ssh_key_id = (configuration.get("ssh_key_id") or "").strip()

    client = DigitalOceanApiClient(api_token)
    token_check = client.validate_token()
    if not token_check.get("ok"):
        return {"ok": False, "message": "DigitalOcean credentials invalid.", "details": {}}

    if not ssh_key_id:
        return {"ok": False, "message": "SSH key ID is not configured.", "details": {}}

    if not client.ssh_key_exists(ssh_key_id):
        return {"ok": False, "message": "SSH key not found.", "details": {"ssh_key_id": ssh_key_id}}

    return {
        "ok": True,
        "message": "SSH key found in DigitalOcean account.",
        "details": {"ssh_key_id": ssh_key_id},
    }
