"""Model registry and lifecycle management API — admin-controlled only."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.api.auth import AuthUser, require_admin
from backend.api.model_registry_schemas import (
    ActiveModelResponse,
    ModelLifecycleActionResponse,
    ModelRegistryDetailResponse,
    ModelRegistryListResponse,
    model_to_item,
)
from backend.models.database import get_db
from backend.services.model_lifecycle_service import ModelLifecycleError, ModelLifecycleService
from backend.services.model_registry_service import ModelRegistryService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/models", tags=["Model Registry"])


@router.get("", response_model=ModelRegistryListResponse, summary="List all registered models")
def list_models(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ModelRegistryListResponse:
    models = ModelRegistryService().list_models(db)
    return ModelRegistryListResponse(models=[model_to_item(model) for model in models])


@router.get("/active", response_model=ActiveModelResponse, summary="Get active deployed model")
def get_active_model(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
    model_name: Optional[str] = Query(default=None),
) -> ActiveModelResponse:
    active = ModelLifecycleService().get_active_model(db, model_name)
    if active is None:
        return ActiveModelResponse(model=None, message="No active deployed model.")
    return ActiveModelResponse(
        model=model_to_item(active),
        message=f"Active model: {active.model_name} v{active.version}",
    )


@router.get("/{model_id}", response_model=ModelRegistryDetailResponse, summary="Model details")
def get_model(
    model_id: str,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ModelRegistryDetailResponse:
    model = ModelRegistryService().get_model(db, model_id)
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model not found.")
    return ModelRegistryDetailResponse(model=model_to_item(model))


@router.post(
    "/{model_id}/approve",
    response_model=ModelLifecycleActionResponse,
    summary="Approve an evaluated model (admin)",
)
def approve_model(
    model_id: str,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ModelLifecycleActionResponse:
    service = ModelLifecycleService()
    try:
        model = service.approve_model(db, model_id)
    except ModelLifecycleError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ModelLifecycleActionResponse(
        model=model_to_item(model),
        message=f"Model {model.model_name} v{model.version} approved.",
    )


@router.post(
    "/{model_id}/deploy",
    response_model=ModelLifecycleActionResponse,
    summary="Deploy an approved model (admin)",
)
def deploy_model(
    model_id: str,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ModelLifecycleActionResponse:
    service = ModelLifecycleService()
    try:
        model = service.deploy_model(db, model_id)
    except ModelLifecycleError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ModelLifecycleActionResponse(
        model=model_to_item(model),
        message=f"Model {model.model_name} v{model.version} deployed. Previous active model archived.",
    )


@router.post(
    "/{model_id}/archive",
    response_model=ModelLifecycleActionResponse,
    summary="Archive a model (admin)",
)
def archive_model(
    model_id: str,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ModelLifecycleActionResponse:
    service = ModelLifecycleService()
    try:
        model = service.archive_model(db, model_id)
    except ModelLifecycleError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ModelLifecycleActionResponse(
        model=model_to_item(model),
        message=f"Model {model.model_name} v{model.version} archived.",
    )
