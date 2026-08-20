"""Model evaluation API — admin-triggered evaluation only."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.api.auth import AuthUser, require_admin
from backend.api.evaluation_schemas import (
    EvaluableModelListResponse,
    EvaluationJobDetailResponse,
    EvaluationJobListResponse,
    EvaluationStartRequest,
    EvaluationStartResponse,
    job_to_item,
    model_to_item,
)
from backend.models.database import get_db
from backend.services.evaluation_job_service import EvaluationJobError, EvaluationJobService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/evaluation", tags=["Evaluation"])


@router.post(
    "/start",
    response_model=EvaluationStartResponse,
    summary="Start model evaluation (admin manual trigger)",
)
def evaluation_start(
    payload: EvaluationStartRequest,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> EvaluationStartResponse:
    """Create an evaluation job and dispatch it to the worker.

    Evaluation runs ONLY when an admin calls this endpoint.
    """
    service = EvaluationJobService()
    try:
        job = service.start_evaluation(
            db,
            model_version=payload.model_version.strip(),
            evaluation_dataset=payload.evaluation_dataset.strip(),
            created_by=admin.id,
            dispatch=True,
        )
    except EvaluationJobError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return EvaluationStartResponse(
        evaluation_id=job.evaluation_id,
        status=job.status.value,
    )


@router.get("/jobs", response_model=EvaluationJobListResponse, summary="List evaluation jobs")
def list_evaluation_jobs(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> EvaluationJobListResponse:
    jobs = EvaluationJobService().list_jobs(db)
    return EvaluationJobListResponse(jobs=[job_to_item(job) for job in jobs])


@router.get(
    "/jobs/{evaluation_id}",
    response_model=EvaluationJobDetailResponse,
    summary="Evaluation job details",
)
def evaluation_job_detail(
    evaluation_id: str,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> EvaluationJobDetailResponse:
    job = EvaluationJobService().get_job(db, evaluation_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluation job not found.")
    return EvaluationJobDetailResponse(job=job_to_item(job))


@router.get("/models", response_model=EvaluableModelListResponse, summary="List evaluable models")
def list_evaluable_models(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> EvaluableModelListResponse:
    models = EvaluationJobService().list_evaluable_models(db)
    return EvaluableModelListResponse(models=[model_to_item(model) for model in models])
