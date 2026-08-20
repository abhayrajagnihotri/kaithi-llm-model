"""Production model version and deployment API."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.api.auth import AuthUser, get_current_user, require_admin
from backend.models.database import get_db
from backend.services.model_service import ModelService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/model", tags=["Model"])

_model_service: ModelService | None = None


def get_model_service() -> ModelService:
    global _model_service
    if _model_service is None:
        _model_service = ModelService()
    return _model_service


class ModelVersionResponse(BaseModel):
    success: bool = True
    model_name: str
    version: str
    accuracy: Optional[float] = None
    created_at: Optional[str] = None
    path: Optional[str] = None
    device: str
    loaded: bool
    status: str


class RollbackResponse(BaseModel):
    success: bool = True
    model_name: str
    version: str
    accuracy: float
    message: str


@router.get("/version", response_model=ModelVersionResponse, summary="Current production model version")
def model_version(
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ModelService = Depends(get_model_service),
) -> ModelVersionResponse:
    info = service.get_current_version(db)
    return ModelVersionResponse(**info)


@router.post("/rollback", response_model=RollbackResponse, summary="Rollback to previous archived model")
def rollback_model(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
    service: ModelService = Depends(get_model_service),
) -> RollbackResponse:
    try:
        entry = service.rollback_model(db)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return RollbackResponse(
        model_name=entry.model_name,
        version=entry.version,
        accuracy=entry.accuracy,
        message=f"Rolled back to {entry.model_name} v{entry.version}",
    )
