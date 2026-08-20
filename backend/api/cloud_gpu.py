"""Admin cloud GPU API — providers, catalog, instances."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.api.auth import AuthUser, require_admin
from backend.gpu.services.aws_catalog_sync import AwsCatalogSyncService
from backend.gpu.services.digitalocean_api import DigitalOceanApiClient
from backend.gpu.services.digitalocean_catalog_sync import DigitalOceanCatalogSyncService
from backend.gpu.services.gcp_catalog_sync import GcpCatalogSyncService
from backend.gpu.services.spawn_preflight import validate_digitalocean_ssh_key
from backend.gpu.providers.factory import create_provider
from backend.models.database import get_db
from backend.services.admin_audit_service import AdminAuditService
from backend.services.cloud_provider_credentials import (
    decrypt_credentials_blob,
    parse_configuration_blob,
    provider_record_is_configured,
)
from backend.services.cloud_provider_service import CloudProviderService, normalize_catalog_provider_filter

router = APIRouter(prefix="/admin/cloud", tags=["Admin Cloud GPU"])


class CloudProviderCredentialsRequest(BaseModel):
    provider_name: str = Field(..., min_length=1, max_length=64)
    credentials: dict[str, str] = Field(default_factory=dict)
    configuration: Optional[dict[str, str]] = None


class CloudProviderListResponse(BaseModel):
    success: bool = True
    providers: list[dict[str, Any]] = Field(default_factory=list)


class GpuCatalogResponse(BaseModel):
    success: bool = True
    provider: Optional[str] = None
    gpus: list[dict[str, Any]] = Field(default_factory=list)


class GpuPricingResponse(BaseModel):
    success: bool = True
    provider: Optional[str] = None
    pricing: list[dict[str, Any]] = Field(default_factory=list)


class GpuInstancesResponse(BaseModel):
    success: bool = True
    instances: list[dict[str, Any]] = Field(default_factory=list)


class CostEstimateResponse(BaseModel):
    success: bool = True
    hourly_cost: float
    estimated_cost: float
    gpu_name: str
    provider_name: str


class CatalogSyncResponse(BaseModel):
    success: bool = True
    result: dict[str, Any] = Field(default_factory=dict)
    gpus: list[dict[str, Any]] = Field(default_factory=list)


class GpuRegionsResponse(BaseModel):
    success: bool = True
    provider: str
    regions: list[dict[str, Any]] = Field(default_factory=list)
    sizes: list[dict[str, Any]] = Field(default_factory=list)


class SshKeyValidateResponse(BaseModel):
    success: bool = True
    ok: bool
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


@router.get("/providers", response_model=CloudProviderListResponse)
def list_cloud_providers(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CloudProviderListResponse:
    service = CloudProviderService()
    providers = service.list_providers(db) or []
    return CloudProviderListResponse(providers=providers)


@router.post("/providers/credentials", response_model=CloudProviderListResponse)
def configure_provider_credentials(
    payload: CloudProviderCredentialsRequest,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CloudProviderListResponse:
    service = CloudProviderService()
    try:
        service.upsert_provider_credentials(
            db,
            provider_name=payload.provider_name,
            credentials=payload.credentials,
            configuration=payload.configuration,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    AdminAuditService().log_action(
        db,
        admin_user_id=admin.id,
        action="cloud.provider.configure",
        resource_type="cloud_provider",
        resource_id=payload.provider_name,
        ip_address=request.client.host if request.client else None,
    )
    return CloudProviderListResponse(providers=service.list_providers(db) or [])


@router.get("/gpu-catalog", response_model=GpuCatalogResponse)
def list_gpu_catalog(
    provider: Optional[str] = None,
    compute_type: Optional[str] = None,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuCatalogResponse:
    service = CloudProviderService()
    provider_filter = normalize_catalog_provider_filter(provider)
    gpus = (
        service.list_gpu_catalog(
            db, provider_name=provider_filter, compute_type=compute_type
        )
        or []
    )
    return GpuCatalogResponse(
        provider=provider_filter or "all",
        gpus=gpus,
    )


@router.get("/gpu-pricing", response_model=GpuPricingResponse)
def list_gpu_pricing(
    provider: Optional[str] = None,
    compute_type: Optional[str] = None,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuPricingResponse:
    service = CloudProviderService()
    provider_filter = normalize_catalog_provider_filter(provider)
    pricing = (
        service.list_gpu_pricing(
            db, provider_name=provider_filter, compute_type=compute_type
        )
        or []
    )
    return GpuPricingResponse(
        provider=provider_filter or "all",
        pricing=pricing,
    )


def _run_catalog_sync(db: Session, *, provider_name: str) -> dict[str, Any]:
    service = CloudProviderService()
    name = provider_name.strip().lower()
    provider_record = service.get_provider_by_name(db, name)
    if provider_record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found.")

    if not provider_record_is_configured(
        name,
        encrypted_credentials=provider_record.encrypted_credentials,
        configuration_raw=provider_record.configuration,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{name} credentials not configured.",
        )

    if name == "digitalocean":
        try:
            return DigitalOceanCatalogSyncService().sync(db, provider_record=provider_record)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if name == "aws":
        try:
            return AwsCatalogSyncService().sync(db, provider_record=provider_record)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if name == "google_cloud":
        try:
            return GcpCatalogSyncService().sync(db, provider_record=provider_record)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Catalog sync is not supported for provider '{name}'.",
    )


@router.post("/gpu-catalog/sync", response_model=CatalogSyncResponse)
def sync_gpu_catalog(
    provider: str = "digitalocean",
    request: Request = ...,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CatalogSyncResponse:
    name = provider.strip().lower()
    if name in {"", "all", "*"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Select a specific provider to sync the GPU catalog.",
        )

    result = _run_catalog_sync(db, provider_name=name)

    service = CloudProviderService()
    AdminAuditService().log_action(
        db,
        admin_user_id=admin.id,
        action="cloud.gpu_catalog.sync",
        resource_type="cloud_provider",
        resource_id=name,
        ip_address=request.client.host if request and request.client else None,
    )
    gpus = service.list_gpu_catalog(db, provider_name=name) or []
    return CatalogSyncResponse(result=result, gpus=gpus)


@router.get("/gpu-regions", response_model=GpuRegionsResponse)
def list_gpu_regions(
    provider: str = "digitalocean",
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuRegionsResponse:
    name = provider.strip().lower()
    if name != "digitalocean":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Region availability is currently supported for DigitalOcean only.",
        )

    service = CloudProviderService()
    provider_record = service.get_provider_by_name(db, name)
    if provider_record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found.")

    if not provider_record_is_configured(
        name,
        encrypted_credentials=provider_record.encrypted_credentials,
        configuration_raw=provider_record.configuration,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="DigitalOcean credentials not configured.",
        )

    credentials = decrypt_credentials_blob(provider_record.encrypted_credentials)
    configuration = parse_configuration_blob(provider_record.configuration)
    api_token = credentials.get("api_token") or credentials.get("do_token") or ""
    default_region = (configuration.get("region") or "").strip()
    try:
        payload = DigitalOceanApiClient(api_token).regions_with_gpu_availability(
            default_region=default_region,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="DigitalOcean credentials invalid.",
        ) from exc

    return GpuRegionsResponse(
        provider=name,
        regions=payload.get("regions") or [],
        sizes=payload.get("sizes") or [],
    )


class GcpConnectRequest(BaseModel):
    credentials: dict[str, str] = Field(default_factory=dict)
    configuration: Optional[dict[str, str]] = None


class GcpProviderStatusResponse(BaseModel):
    success: bool = True
    provider: str = "google_cloud"
    configured: bool = False
    status: str = "INACTIVE"
    validation: dict[str, Any] = Field(default_factory=dict)


@router.post("/providers/google-cloud/connect", response_model=CloudProviderListResponse)
def connect_google_cloud_provider(
    payload: GcpConnectRequest,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CloudProviderListResponse:
    """Save Google Cloud credentials and validate connectivity."""
    service = CloudProviderService()
    try:
        service.upsert_provider_credentials(
            db,
            provider_name="google_cloud",
            credentials=payload.credentials,
            configuration=payload.configuration,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    provider_record = service.get_provider_by_name(db, "google_cloud")
    validation: dict[str, Any] = {"ok": False, "message": "Not validated."}
    if provider_record is not None:
        try:
            driver = create_provider("google_cloud", cloud_provider_record=provider_record)
            validation = driver.validate_connection()
        except Exception as exc:
            validation = {"ok": False, "message": str(exc), "details": {}}

    AdminAuditService().log_action(
        db,
        admin_user_id=admin.id,
        action="cloud.provider.connect",
        resource_type="cloud_provider",
        resource_id="google_cloud",
        ip_address=request.client.host if request.client else None,
    )
    providers = service.list_providers(db) or []
    if not validation.get("ok"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(validation.get("message") or "Google Cloud credential validation failed."),
        )
    return CloudProviderListResponse(providers=providers)


@router.get("/providers/google-cloud/status", response_model=GcpProviderStatusResponse)
def google_cloud_provider_status(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GcpProviderStatusResponse:
    """Return Google Cloud provider configuration and live validation status."""
    service = CloudProviderService()
    provider_record = service.get_provider_by_name(db, "google_cloud")
    if provider_record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found.")

    configured = provider_record_is_configured(
        "google_cloud",
        encrypted_credentials=provider_record.encrypted_credentials,
        configuration_raw=provider_record.configuration,
    )
    validation: dict[str, Any] = {"ok": False, "message": "Credentials not configured."}
    if configured:
        try:
            driver = create_provider("google_cloud", cloud_provider_record=provider_record)
            validation = driver.validate_connection()
        except Exception as exc:
            validation = {"ok": False, "message": str(exc), "details": {}}

    return GcpProviderStatusResponse(
        configured=configured,
        status=provider_record.status.value,
        validation=validation,
    )


@router.post("/providers/digitalocean/validate-ssh-key", response_model=SshKeyValidateResponse)
def validate_digitalocean_ssh_key_endpoint(
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SshKeyValidateResponse:
    try:
        result = validate_digitalocean_ssh_key(db)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    AdminAuditService().log_action(
        db,
        admin_user_id=admin.id,
        action="cloud.provider.validate_ssh_key",
        resource_type="cloud_provider",
        resource_id="digitalocean",
        ip_address=request.client.host if request.client else None,
    )
    return SshKeyValidateResponse(
        ok=bool(result.get("ok")),
        message=str(result.get("message") or ""),
        details=result.get("details") or {},
    )


@router.get("/instances", response_model=GpuInstancesResponse)
def list_gpu_instances(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuInstancesResponse:
    service = CloudProviderService()
    instances = service.list_active_instances(db) or []
    return GpuInstancesResponse(instances=instances)


@router.get("/estimate-cost", response_model=CostEstimateResponse)
def estimate_training_cost(
    catalog_id: str,
    epochs: int = 3,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CostEstimateResponse:
    service = CloudProviderService()
    catalog = service.get_catalog_entry(db, catalog_id)
    if catalog is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="GPU catalog entry not found.")

    from backend.models.cloud_provider import CloudProvider

    provider = db.get(CloudProvider, catalog.provider_id)
    estimated = service.estimate_training_cost(catalog, epochs=epochs)
    return CostEstimateResponse(
        hourly_cost=catalog.hourly_cost,
        estimated_cost=estimated,
        gpu_name=catalog.gpu_name,
        provider_name=provider.provider_name if provider else "unknown",
    )
