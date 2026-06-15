"""Training automation API routes."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.api.auth import AuthUser, get_current_user, require_admin
from backend.api.training_schemas import (
    TrainingHistoryResponse,
    TrainingStartResponse,
    TrainingStatusResponse,
    job_to_item,
)
from backend.config.training import get_training_config
from backend.models.database import get_db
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


@router.post("/start", response_model=TrainingStartResponse, summary="Manual training trigger (testing)")
def training_start(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TrainingStartResponse:
    config = get_training_config()
    if not config.enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Training automation is disabled (TRAINING_ENABLED=false).",
        )

    service = TrainingService()
    result = service.manual_start(db)
    if result.get("job_created"):
        return TrainingStartResponse(
            job_created=True,
            job_id=result.get("job_id"),
            message="Training job created and worker queued.",
        )

    return TrainingStartResponse(
        job_created=False,
        message=(
            f"Training not started — eligible={result.get('eligible_datasets')} "
            f"threshold={result.get('threshold')} active_job={result.get('active_job_exists')}"
        ),
    )
