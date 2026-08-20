"""Admin MLOps API — GPU, models, training lifecycle (admin-only)."""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.api.auth import AuthUser, require_admin
from backend.api.model_registry_schemas import (
    ModelLifecycleActionResponse,
    ModelRegistryListResponse,
    model_to_item,
)
from backend.api.training_schemas import (
    TrainingJobDetailResponse,
    TrainingStartRequest,
    TrainingStartResponse,
    TrainingStatusResponse,
    job_to_detail,
    job_to_item,
)
from backend.models.database import get_db
from backend.services.admin_audit_service import AdminAuditService
from backend.services.gpu_service import GpuService, GpuServiceError
from backend.services.model_download_service import ModelDownloadError, ModelDownloadService
from backend.services.model_lifecycle_service import ModelLifecycleError, ModelLifecycleService
from backend.services.training_job_service import TrainingJobError, TrainingJobService
from backend.services.training_service import TrainingService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["Admin MLOps"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class GpuConfigRequest(BaseModel):
    id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=128)
    provider: str = Field(default="local", max_length=64)
    host: str = Field(default="localhost", max_length=256)
    port: int = Field(default=22, ge=1, le=65535)
    ssh_username: Optional[str] = Field(default=None, max_length=128)
    ssh_password: Optional[str] = None
    ssh_private_key: Optional[str] = None
    api_token: Optional[str] = None
    gpu_type: Optional[str] = Field(default=None, max_length=128)
    cuda_version: Optional[str] = Field(default=None, max_length=32)
    memory_capacity_gb: Optional[float] = Field(default=None, ge=0)
    is_default: bool = False


class GpuConfigResponse(BaseModel):
    success: bool = True
    config: dict[str, Any]


class GpuStatusResponse(BaseModel):
    success: bool = True
    status: dict[str, Any]
    configs: list[dict[str, Any]] = Field(default_factory=list)


class GpuDetailsResponse(BaseModel):
    success: bool = True
    details: dict[str, Any]


class ModelDownloadRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    base_model: str = Field(..., min_length=1, max_length=256)
    version: str = Field(default="1.0.0", max_length=64)


class ModelDownloadResponse(BaseModel):
    success: bool = True
    model: dict[str, Any]
    message: str


class BaseModelListResponse(BaseModel):
    success: bool = True
    models: list[dict[str, Any]] = Field(default_factory=list)


class TrainingActionRequest(BaseModel):
    job_id: str = Field(..., min_length=1, max_length=64)


class TrainingLogsResponse(BaseModel):
    success: bool = True
    job_id: str
    logs: str


class ModelDeployRequest(BaseModel):
    model_id: str = Field(..., min_length=1, max_length=36)


class RestartModelServerResponse(BaseModel):
    success: bool = True
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Audit helper
# ---------------------------------------------------------------------------


def _audit(
    db: Session,
    admin: AuthUser,
    request: Request,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    AdminAuditService().log_action(
        db,
        admin_user_id=admin.id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details,
        ip_address=request.client.host if request.client else None,
    )


# ---------------------------------------------------------------------------
# GPU endpoints
# ---------------------------------------------------------------------------


@router.get("/gpu/status", response_model=GpuStatusResponse, summary="GPU connection status")
def gpu_status(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuStatusResponse:
    service = GpuService()
    configs = service.list_configs(db)
    active = service.get_active_config(db)
    live = service.check_gpu_status(active) if active else service.check_gpu_status(None)
    return GpuStatusResponse(
        status=live.to_dict(),
        configs=[service._config_to_dict(config) for config in configs],
    )


@router.post("/gpu/config", response_model=GpuConfigResponse, summary="Add/update GPU configuration")
def gpu_config_upsert(
    payload: GpuConfigRequest,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuConfigResponse:
    service = GpuService()
    try:
        config = service.upsert_config(
            db,
            config_id=payload.id,
            name=payload.name,
            provider=payload.provider,
            host=payload.host,
            port=payload.port,
            ssh_username=payload.ssh_username,
            ssh_password=payload.ssh_password,
            ssh_private_key=payload.ssh_private_key,
            api_token=payload.api_token,
            gpu_type=payload.gpu_type,
            cuda_version=payload.cuda_version,
            memory_capacity_gb=payload.memory_capacity_gb,
            is_default=payload.is_default,
        )
    except GpuServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    _audit(
        db,
        admin,
        request,
        "gpu.config.upsert",
        "gpu_configuration",
        config.id,
        {"name": config.name, "host": config.host},
    )
    return GpuConfigResponse(config=service._config_to_dict(config))


@router.post("/gpu/validate", response_model=GpuStatusResponse, summary="Validate GPU connection")
def gpu_validate(
    request: Request,
    config_id: Optional[str] = None,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuStatusResponse:
    service = GpuService()
    try:
        live = service.connect_gpu(db, config_id)
    except GpuServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    _audit(db, admin, request, "gpu.validate", "gpu_configuration", config_id)
    configs = service.list_configs(db)
    return GpuStatusResponse(
        status=live.to_dict(),
        configs=[service._config_to_dict(config) for config in configs],
    )


@router.get("/gpu/details", response_model=GpuDetailsResponse, summary="GPU configuration details")
def gpu_details(
    config_id: Optional[str] = None,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GpuDetailsResponse:
    service = GpuService()
    try:
        details = service.get_gpu_details(db, config_id)
    except GpuServiceError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return GpuDetailsResponse(details=details)


@router.post(
    "/gpu/restart-model-server",
    response_model=RestartModelServerResponse,
    summary="Restart model server with deployed checkpoint",
)
def gpu_restart_model_server(
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> RestartModelServerResponse:
    service = GpuService()
    try:
        result = service.restart_model_server(db)
    except GpuServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    _audit(db, admin, request, "model_server.restart", "model_server")
    return RestartModelServerResponse(message=result["message"], details=result)


# ---------------------------------------------------------------------------
# Model endpoints
# ---------------------------------------------------------------------------


@router.get("/models", response_model=ModelRegistryListResponse, summary="List registered models")
def admin_list_models(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ModelRegistryListResponse:
    from backend.services.model_registry_service import ModelRegistryService

    models = ModelRegistryService().list_models(db)
    return ModelRegistryListResponse(models=[model_to_item(model) for model in models])


@router.get("/models/base", response_model=BaseModelListResponse, summary="List downloaded base models")
def admin_list_base_models(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> BaseModelListResponse:
    service = ModelDownloadService()
    records = service.list_base_models(db)
    return BaseModelListResponse(models=[service.to_dict(record) for record in records])


@router.post("/models/download", response_model=ModelDownloadResponse, summary="Download base model")
def admin_download_model(
    payload: ModelDownloadRequest,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ModelDownloadResponse:
    service = ModelDownloadService()
    try:
        record = service.queue_download(
            db,
            name=payload.name,
            base_model=payload.base_model,
            version=payload.version,
        )
    except ModelDownloadError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    _audit(
        db,
        admin,
        request,
        "model.download.start",
        "base_model",
        record.id,
        {"name": payload.name, "base_model": payload.base_model},
    )
    return ModelDownloadResponse(
        model=service.to_dict(record),
        message=f"Download queued for {record.huggingface_id}.",
    )


@router.post("/models/deploy", response_model=ModelLifecycleActionResponse, summary="Deploy model")
def admin_deploy_model(
    payload: ModelDeployRequest,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ModelLifecycleActionResponse:
    service = ModelLifecycleService()
    try:
        model = service.deploy_model(db, payload.model_id)
    except ModelLifecycleError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    _audit(
        db,
        admin,
        request,
        "model.deploy",
        "model_registry",
        model.id,
        {"model_name": model.model_name, "version": model.version},
    )
    return ModelLifecycleActionResponse(
        model=model_to_item(model),
        message=f"Model {model.model_name} v{model.version} deployed.",
    )


# ---------------------------------------------------------------------------
# Training endpoints
# ---------------------------------------------------------------------------


@router.post("/training/start", response_model=TrainingStartResponse, summary="Start training job")
def admin_training_start(
    payload: TrainingStartRequest,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TrainingStartResponse:
    if not payload.dataset_version and not payload.dataset_version_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="dataset_version or dataset_version_id is required.",
        )

    config_dict = (
        payload.training_config.model_dump(exclude_none=True) if payload.training_config else None
    )
    gpu_service = GpuService()
    try:
        job = gpu_service.start_training(
            db,
            model_name=payload.model_name,
            dataset_version=payload.dataset_version,
            dataset_version_id=payload.dataset_version_id,
            training_config=config_dict,
            created_by=admin.id,
            cloud_provider_id=payload.cloud_provider_id,
            gpu_catalog_id=payload.gpu_catalog_id,
        )
    except GpuServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    _audit(
        db,
        admin,
        request,
        "training.start",
        "training_job",
        job.job_id,
        {"model_name": payload.model_name},
    )
    return TrainingStartResponse(
        job_id=job.job_id,
        status=job.status.value,
        message="Training job created and dispatched to GPU worker.",
        job=job_to_item(job),
    )


@router.post("/training/stop", response_model=TrainingJobDetailResponse, summary="Stop training job")
def admin_training_stop(
    payload: TrainingActionRequest,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TrainingJobDetailResponse:
    gpu_service = GpuService()
    try:
        job = gpu_service.stop_training(db, payload.job_id)
    except GpuServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    _audit(db, admin, request, "training.stop", "training_job", job.job_id)
    return TrainingJobDetailResponse(job=job_to_detail(job))


@router.post("/training/pause", response_model=TrainingJobDetailResponse, summary="Pause training job")
def admin_training_pause(
    payload: TrainingActionRequest,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TrainingJobDetailResponse:
    gpu_service = GpuService()
    try:
        job = gpu_service.pause_training(db, payload.job_id)
    except GpuServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    _audit(db, admin, request, "training.pause", "training_job", job.job_id)
    return TrainingJobDetailResponse(job=job_to_detail(job))


@router.post("/training/resume", response_model=TrainingJobDetailResponse, summary="Resume training job")
def admin_training_resume(
    payload: TrainingActionRequest,
    request: Request,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TrainingJobDetailResponse:
    gpu_service = GpuService()
    try:
        job = gpu_service.resume_training(db, payload.job_id)
    except GpuServiceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    _audit(db, admin, request, "training.resume", "training_job", job.job_id)
    return TrainingJobDetailResponse(job=job_to_detail(job))


@router.get("/training/status", response_model=TrainingStatusResponse, summary="Training status")
def admin_training_status(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TrainingStatusResponse:
    service = TrainingService()
    snapshot = service.get_current_status(db)
    current = snapshot["current_job"]
    return TrainingStatusResponse(
        active=snapshot["active"],
        eligible_datasets=snapshot["eligible_datasets"],
        threshold=snapshot["threshold"],
        training_enabled=snapshot["training_enabled"],
        current_job=job_to_item(current) if current else None,
    )


@router.get(
    "/training/logs/{job_id}",
    response_model=TrainingLogsResponse,
    summary="Training job logs",
)
def admin_training_logs(
    job_id: str,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TrainingLogsResponse:
    service = TrainingJobService()
    try:
        logs = service.get_training_logs(db, job_id)
    except TrainingJobError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return TrainingLogsResponse(job_id=job_id, logs=logs)
