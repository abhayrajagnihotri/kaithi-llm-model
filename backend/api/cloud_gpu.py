"""Admin cloud GPU API — providers, catalog, instances."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.api.auth import AuthUser, require_admin
from backend.models.database import get_db
from backend.services.admin_audit_service import AdminAuditService
from backend.services.cloud_provider_service import CloudProviderService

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
    gpus: list[dict[str, Any]] = Field(default_factory=list)


class GpuInstancesResponse(BaseModel):
    success: bool = True
    instances: list[dict[str, Any]] = Field(default_factory=list)


class CostEstimateResponse(BaseModel):
    success: bool = True
    hourly_cost: float
    estimated_cost: float
    gpu_name: str
    provider_name: str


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
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuCatalogResponse:
    service = CloudProviderService()
    gpus = service.list_gpu_catalog(db, provider_name=provider) or []
    return GpuCatalogResponse(gpus=gpus)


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
