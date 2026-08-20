"""Training automation API routes."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.api.auth import AuthUser, get_current_user, require_admin
from backend.api.training_schemas import (
    TrainingCheckpointItem,
    TrainingCheckpointListResponse,
    TrainingHistoryResponse,
    TrainingJobCreateRequest,
    TrainingJobCreateResponse,
    TrainingJobDetailResponse,
    TrainingJobListResponse,
    TrainingJobStatusUpdateRequest,
    TrainingLogsResponse,
    TrainingModelDownloadResponse,
    TrainingStartRequest,
    TrainingStartResponse,
    TrainingStatusResponse,
    job_to_detail,
    job_to_item,
)
from backend.models.database import get_db
from backend.services.gpu_environment import detect_gpu
from backend.services.training_checkpoint_service import TrainingCheckpointService
from backend.services.training_job_service import TrainingJobError, TrainingJobService
from backend.services.training_preflight import training_display_status
from backend.services.training_service import TrainingService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/training", tags=["Training"])


@router.get("/status", response_model=TrainingStatusResponse, summary="Current training job status")
def training_status(
    user: AuthUser = Depends(get_current_user),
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


@router.get("/history", response_model=TrainingHistoryResponse, summary="Training job history")
def training_history(
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TrainingHistoryResponse:
    service = TrainingService()
    jobs = service.list_history(db)
    return TrainingHistoryResponse(jobs=[job_to_item(job) for job in jobs])


@router.post(
    "/start",
    response_model=TrainingStartResponse,
    summary="Start model training (admin manual trigger)",
)
def training_start(
    payload: TrainingStartRequest,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TrainingStartResponse:
    """Create a training job and dispatch it to the GPU worker.

    Training runs ONLY when an admin calls this endpoint. No automatic or
    scheduled training occurs.
    """
    if not payload.dataset_version and not payload.dataset_version_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="dataset_version or dataset_version_id is required.",
        )

    config_dict = (
        payload.training_config.model_dump(exclude_none=True)
        if payload.training_config
        else None
    )
    service = TrainingJobService()
    try:
        job = service.start_training(
            db,
            model_name=payload.model_name,
            dataset_version_id=payload.dataset_version_id,
            dataset_version=payload.dataset_version,
            training_config=config_dict,
            created_by=admin.id,
            dispatch=True,
            cloud_provider_id=payload.cloud_provider_id,
            gpu_catalog_id=payload.gpu_catalog_id,
            gpu_instance_id=payload.gpu_instance_id,
        )
    except TrainingJobError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return TrainingStartResponse(
        job_id=job.job_id,
        status=job.status.value,
        message="Training job created and dispatched to GPU worker.",
        job=job_to_item(job),
    )


@router.get("/gpu-info", summary="GPU environment info (admin)")
def gpu_info(_admin: AuthUser = Depends(require_admin)) -> dict:
    from backend.config.training import get_training_config

    config = get_training_config()
    info = detect_gpu(simulation_mode=config.simulation_mode)
    return {"success": True, "gpu": info.to_dict(), "simulation_mode": config.simulation_mode}


@router.post("/jobs", response_model=TrainingJobCreateResponse, summary="Create a training job")
def create_training_job(
    payload: TrainingJobCreateRequest,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TrainingJobCreateResponse:
    if not payload.dataset_version and not payload.dataset_version_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="dataset_version or dataset_version_id is required.",
        )
    service = TrainingJobService()
    try:
        job = service.create_job(
            db,
            model_name=payload.model_name,
            dataset_version_id=payload.dataset_version_id,
            dataset_version=payload.dataset_version,
            training_type=payload.training_type,
            created_by=admin.id,
        )
    except TrainingJobError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return TrainingJobCreateResponse(job_id=job.job_id, status=job.status.value, job=job_to_item(job))


@router.get("/jobs", response_model=TrainingJobListResponse, summary="List training jobs")
def list_training_jobs(
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TrainingJobListResponse:
    is_admin = user.role == "admin"
    jobs = TrainingJobService().list_jobs(
        db,
        created_by=None if is_admin else user.id,
    )
    return TrainingJobListResponse(jobs=[job_to_item(job) for job in jobs])


def _get_job_or_404(db: Session, job_id: str, user: AuthUser) -> TrainingJob:
    service = TrainingJobService()
    job = service.get_job(db, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Training job not found.")
    try:
        service.assert_job_access(job, user.id, is_admin=user.role == "admin")
    except TrainingJobError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return job


@router.get("/jobs/{job_id}", response_model=TrainingJobDetailResponse, summary="Training job details")
def training_job_detail(
    job_id: str,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TrainingJobDetailResponse:
    job = _get_job_or_404(db, job_id, user)
    return TrainingJobDetailResponse(job=job_to_detail(job))


@router.get("/jobs/{job_id}/logs", response_model=TrainingLogsResponse, summary="Training job logs")
def training_job_logs(
    job_id: str,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TrainingLogsResponse:
    job = _get_job_or_404(db, job_id, user)
    return TrainingLogsResponse(job_id=job.job_id, logs=job.training_logs or "")


@router.get(
    "/jobs/{job_id}/checkpoints",
    response_model=TrainingCheckpointListResponse,
    summary="Training job checkpoints",
)
def training_job_checkpoints(
    job_id: str,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TrainingCheckpointListResponse:
    job = _get_job_or_404(db, job_id, user)
    rows = TrainingCheckpointService().list_for_job(db, job.id)
    return TrainingCheckpointListResponse(
        checkpoints=[TrainingCheckpointItem(**row) for row in rows]
    )


@router.get(
    "/jobs/{job_id}/model/download",
    response_model=TrainingModelDownloadResponse,
    summary="Signed URL for trained model download",
)
def training_job_model_download(
    job_id: str,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TrainingModelDownloadResponse:
    job = _get_job_or_404(db, job_id, user)
    service = TrainingJobService()
    try:
        url = service.get_model_download_url(db, job.id)
    except TrainingJobError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return TrainingModelDownloadResponse(job_id=job.job_id, download_url=url, expires_in=3600)


@router.post(
    "/jobs/{job_id}/resume",
    response_model=TrainingJobDetailResponse,
    summary="Resume paused or checkpointed training job",
)
def resume_training_job(
    job_id: str,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TrainingJobDetailResponse:
    service = TrainingJobService()
    try:
        job = service.resume_job(db, job_id)
    except TrainingJobError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return TrainingJobDetailResponse(job=job_to_detail(job))


@router.patch(
    "/jobs/{job_id}/status",
    response_model=TrainingJobDetailResponse,
    summary="Update training job status (GPU worker)",
)
def update_training_job_status(
    job_id: str,
    payload: TrainingJobStatusUpdateRequest,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TrainingJobDetailResponse:
    service = TrainingJobService()
    try:
        job = service.update_status(
            db,
            job_id,
            status=payload.status,
            progress=payload.progress,
            error_message=payload.error_message,
            checkpoint_path=payload.checkpoint_path,
            accuracy_score=payload.accuracy_score,
            message=payload.message,
        )
    except TrainingJobError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return TrainingJobDetailResponse(job=job_to_detail(job))


@router.post(
    "/jobs/{job_id}/cancel",
    response_model=TrainingJobDetailResponse,
    summary="Cancel a training job",
)
def cancel_training_job(
    job_id: str,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TrainingJobDetailResponse:
    service = TrainingJobService()
    try:
        job = service.cancel_job(db, job_id)
    except TrainingJobError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return TrainingJobDetailResponse(job=job_to_detail(job))
