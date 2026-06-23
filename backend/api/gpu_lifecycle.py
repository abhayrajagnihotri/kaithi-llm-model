"""Clean GPU lifecycle REST API.

    POST   /api/gpu/create
    GET    /api/gpu/list
    GET    /api/gpu/{id}
    POST   /api/gpu/{id}/start
    POST   /api/gpu/{id}/stop
    POST   /api/gpu/{id}/restart
    DELETE /api/gpu/{id}
    GET    /api/gpu/{id}/metrics
    GET    /api/gpu/providers          (supported + configured providers)
"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api.auth import AuthUser, require_admin
from backend.gpu.domain import GpuProviderError
from backend.gpu.providers.factory import (
    create_provider,
    is_provider_configured,
    supported_providers,
)
from backend.gpu.services.gpu_manager import (
    GpuManager,
    GpuManagerError,
    GpuNotFoundError,
)
from backend.models.cloud_provider import CloudProvider
from backend.models.database import get_db
from backend.models.gpu_instance import GpuPurpose
from backend.services.admin_audit_service import AdminAuditService

router = APIRouter(prefix="/gpu", tags=["GPU Lifecycle"])

_manager = GpuManager()


class CreateGpuRequest(BaseModel):
    provider: str = Field(..., min_length=1, max_length=64)
    catalog_id: Optional[str] = None
    instance_type: Optional[str] = None
    region: Optional[str] = None
    gpu_type: Optional[str] = None
    name: Optional[str] = Field(None, max_length=128)
    purpose: GpuPurpose = GpuPurpose.TRAINING


class GpuResponse(BaseModel):
    success: bool = True
    instance: dict[str, Any]


class GpuListResponse(BaseModel):
    success: bool = True
    instances: list[dict[str, Any]] = Field(default_factory=list)


class GpuMetricsResponse(BaseModel):
    success: bool = True
    metrics: dict[str, Any]


class ProvidersResponse(BaseModel):
    success: bool = True
    providers: list[dict[str, Any]] = Field(default_factory=list)


class ValidateResponse(BaseModel):
    success: bool = True
    ok: bool
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


def _audit(db: Session, admin: AuthUser, request: Request, action: str, resource_id: str) -> None:
    AdminAuditService().log_action(
        db,
        admin_user_id=admin.id,
        action=action,
        resource_type="gpu_instance",
        resource_id=resource_id,
        ip_address=request.client.host if request.client else None,
    )


@router.get("/providers", response_model=ProvidersResponse)
def list_providers(
    _admin: AuthUser = Depends(require_admin),
) -> ProvidersResponse:
    return ProvidersResponse(
        providers=[
            {"provider": name, "configured": is_provider_configured(name)}
            for name in supported_providers()
        ]
    )


@router.post("/providers/{provider}/validate", response_model=ValidateResponse)
def validate_provider(
    provider: str,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ValidateResponse:
    """Live credential check against the provider's API (no simulation)."""
    name = provider.strip().lower()
    if name not in supported_providers():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported provider '{provider}'.",
        )
    record = db.scalar(select(CloudProvider).where(CloudProvider.provider_name == name))
    try:
        driver = create_provider(name, cloud_provider_record=record)
        result = driver.validate_connection()
    except GpuProviderError as exc:
        result = {"ok": False, "message": str(exc), "details": {}}

    AdminAuditService().log_action(
        db,
        admin_user_id=admin.id,
        action="gpu.provider.validate",
        resource_type="cloud_provider",
        resource_id=name,
        ip_address=request.client.host if request.client else None,
    )
    return ValidateResponse(
        ok=bool(result.get("ok")),
        message=str(result.get("message", "")),
        details=result.get("details", {}) or {},
    )


@router.get("/list", response_model=GpuListResponse)
def list_gpus(
    include_terminated: bool = False,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuListResponse:
    return GpuListResponse(
        instances=_manager.list_instances(db, include_terminated=include_terminated) or []
    )


@router.post("/create", response_model=GpuResponse, status_code=status.HTTP_201_CREATED)
def create_gpu(
    payload: CreateGpuRequest,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuResponse:
    try:
        instance = _manager.spawn(
            db,
            provider_name=payload.provider,
            catalog_id=payload.catalog_id,
            instance_type=payload.instance_type,
            region=payload.region,
            gpu_type=payload.gpu_type,
            name=payload.name,
            purpose=payload.purpose,
            created_by=admin.id,
        )
    except GpuManagerError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    _audit(db, admin, request, "gpu.create", instance["id"])
    return GpuResponse(instance=instance)


@router.get("/{instance_id}", response_model=GpuResponse)
def get_gpu(
    instance_id: str,
    refresh: bool = True,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuResponse:
    try:
        instance = (
            _manager.refresh_status(db, instance_id)
            if refresh
            else _manager.get_instance(db, instance_id)
        )
    except GpuNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return GpuResponse(instance=instance)


@router.post("/{instance_id}/start", response_model=GpuResponse)
def start_gpu(
    instance_id: str,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuResponse:
    instance = _run_action(db, lambda: _manager.start(db, instance_id))
    _audit(db, admin, request, "gpu.start", instance_id)
    return GpuResponse(instance=instance)


@router.post("/{instance_id}/stop", response_model=GpuResponse)
def stop_gpu(
    instance_id: str,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuResponse:
    instance = _run_action(db, lambda: _manager.stop(db, instance_id))
    _audit(db, admin, request, "gpu.stop", instance_id)
    return GpuResponse(instance=instance)


@router.post("/{instance_id}/restart", response_model=GpuResponse)
def restart_gpu(
    instance_id: str,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuResponse:
    instance = _run_action(db, lambda: _manager.restart(db, instance_id))
    _audit(db, admin, request, "gpu.restart", instance_id)
    return GpuResponse(instance=instance)


@router.delete("/{instance_id}", response_model=GpuResponse)
def delete_gpu(
    instance_id: str,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuResponse:
    instance = _run_action(db, lambda: _manager.delete(db, instance_id))
    _audit(db, admin, request, "gpu.delete", instance_id)
    return GpuResponse(instance=instance)


@router.get("/{instance_id}/metrics", response_model=GpuMetricsResponse)
def gpu_metrics(
    instance_id: str,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuMetricsResponse:
    try:
        metrics = _manager.get_metrics(db, instance_id)
    except GpuNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return GpuMetricsResponse(metrics=metrics)


def _run_action(db: Session, action) -> dict[str, Any]:
    try:
        return action()
    except GpuNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except GpuManagerError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
