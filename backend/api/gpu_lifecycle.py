"""Clean GPU lifecycle REST API.

    POST   /api/gpu/create
    GET    /api/gpu/list
    GET    /api/gpu/instances
    GET    /api/gpu/{id}
    POST   /api/gpu/{id}/start
    POST   /api/gpu/{id}/stop
    POST   /api/gpu/{id}/restart
    POST   /api/gpu/{id}/sync
    DELETE /api/gpu/{id}
    GET    /api/gpu/{id}/metrics
    GET    /api/gpu/{id}/health
    GET    /api/gpu/{id}/bootstrap/logs
    POST   /api/gpu/{id}/bootstrap/retry
    GET    /api/gpu/providers          (supported + configured providers)
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api.auth import AuthUser, require_admin
from backend.gpu.domain import GpuProviderError
from backend.gpu.providers.factory import (
    create_provider,
    supported_providers,
)
from backend.gpu.services.spawn_preflight import validate_gpu_spawn
from backend.gpu.services.gpu_manager import (
    GpuManager,
    GpuManagerError,
    GpuNotFoundError,
)
from backend.models.cloud_provider import CloudProvider
from backend.models.database import get_db
from backend.models.gpu_instance import GpuPurpose
from backend.services.admin_audit_service import AdminAuditService
from backend.services.cloud_provider_credentials import provider_record_is_configured
from backend.services.cloud_provider_service import CloudProviderService

router = APIRouter(prefix="/gpu", tags=["GPU Lifecycle"])

logger = logging.getLogger(__name__)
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


class GpuHealthResponse(BaseModel):
    success: bool = True
    health: dict[str, Any]


class BootstrapLogsResponse(BaseModel):
    success: bool = True
    logs: list[dict[str, Any]] = Field(default_factory=list)


class GpuSyncResponse(BaseModel):
    success: bool = True
    result: dict[str, Any] = Field(default_factory=dict)
    instance: dict[str, Any] = Field(default_factory=dict)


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
    db: Session = Depends(get_db),
) -> ProvidersResponse:
    CloudProviderService().ensure_providers(db)
    providers: list[dict[str, Any]] = []
    for name in supported_providers():
        record = db.scalar(
            select(CloudProvider).where(CloudProvider.provider_name == name)
        )
        configured = (
            provider_record_is_configured(
                name,
                encrypted_credentials=record.encrypted_credentials,
                configuration_raw=record.configuration,
            )
            if record is not None
            else False
        )
        providers.append({"provider": name, "configured": configured})
    return ProvidersResponse(providers=providers)


@router.post("/providers/{provider}/validate", response_model=ValidateResponse)
def validate_provider(
    provider: str,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ValidateResponse:
    """Live credential check against the provider's API (no simulation)."""
    name = provider.strip().lower().replace("-", "_")
    if name in {"gcp", "google", "googlecloud"}:
        name = "google_cloud"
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


@router.get("/instances", response_model=GpuListResponse)
def list_gpu_instances(
    include_terminated: bool = False,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuListResponse:
    """List all GPU pool instances (alias of GET /api/gpu/list)."""
    return list_gpus(include_terminated=include_terminated, _admin=_admin, db=db)


@router.post("/create", response_model=GpuResponse, status_code=status.HTTP_201_CREATED)
def create_gpu(
    payload: CreateGpuRequest,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuResponse:
    logger.info(
        "GPU create request provider=%s catalog_id=%s region=%s instance_type=%s purpose=%s",
        payload.provider,
        payload.catalog_id,
        payload.region,
        payload.instance_type,
        payload.purpose,
    )
    try:
        validate_gpu_spawn(
            db,
            provider_name=payload.provider,
            catalog_id=payload.catalog_id,
            instance_type=payload.instance_type,
            region=payload.region,
        )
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


@router.post("/{instance_id}/sync", response_model=GpuSyncResponse)
def sync_gpu(
    instance_id: str,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuSyncResponse:
    try:
        result = _manager.sync_instance(db, instance_id)
        instance = _manager.get_instance(db, instance_id)
    except GpuNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except GpuProviderError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    except GpuManagerError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    _audit(db, admin, request, "gpu.sync", instance_id)
    return GpuSyncResponse(result=result, instance=instance)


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


@router.get("/{instance_id}/health", response_model=GpuHealthResponse)
def gpu_health(
    instance_id: str,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuHealthResponse:
    try:
        health = _manager.get_health(db, instance_id)
    except GpuNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return GpuHealthResponse(health=health)


@router.get("/{instance_id}/bootstrap/logs", response_model=BootstrapLogsResponse)
def gpu_bootstrap_logs(
    instance_id: str,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> BootstrapLogsResponse:
    try:
        logs = _manager.get_bootstrap_logs(db, instance_id)
    except GpuNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return BootstrapLogsResponse(logs=logs)


@router.post("/{instance_id}/bootstrap/retry", response_model=GpuResponse)
def retry_gpu_bootstrap(
    instance_id: str,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuResponse:
    try:
        instance = _manager.retry_bootstrap(db, instance_id)
    except GpuNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except GpuManagerError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    _audit(db, admin, request, "gpu.bootstrap.retry", instance_id)
    return GpuResponse(instance=instance)


def _run_action(db: Session, action) -> dict[str, Any]:
    try:
        return action()
    except GpuNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except GpuManagerError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
