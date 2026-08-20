"""Admin dataset version management API routes."""

from __future__ import annotations

import json
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.api.auth import AuthUser, require_admin
from backend.api.schemas import (
    DatasetVersionCreateResponse,
    DatasetVersionDetailResponse,
    DatasetVersionListResponse,
    DatasetVersionStatsResponse,
    dataset_version_to_item,
)
from backend.models.database import get_db
from backend.services.dataset_version_service import DatasetVersionError, DatasetVersionService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/datasets/versions", tags=["Dataset Versions"])


class DatasetVersionCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = Field(default=None, max_length=2000)
    version: Optional[str] = Field(default=None, max_length=64)


@router.get("", response_model=DatasetVersionListResponse, summary="List dataset versions")
def list_versions(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DatasetVersionListResponse:
    service = DatasetVersionService(db)
    versions = service.list_versions()
    logger.info("Listed %d dataset versions", len(versions))
    return DatasetVersionListResponse(versions=[dataset_version_to_item(v) for v in versions])


@router.get("/stats", response_model=DatasetVersionStatsResponse, summary="Dataset version statistics")
def version_stats(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DatasetVersionStatsResponse:
    service = DatasetVersionService(db)
    stats = service.get_statistics()
    logger.info(
        "Dataset version stats: total=%d ready=%d draft=%d avg_quality=%.2f",
        stats["total_versions"],
        stats["ready_versions"],
        stats["draft_versions"],
        stats["average_quality_score"],
    )
    return DatasetVersionStatsResponse(
        total_versions=int(stats["total_versions"]),
        ready_versions=int(stats["ready_versions"]),
        draft_versions=int(stats["draft_versions"]),
        average_quality_score=float(stats["average_quality_score"]),
    )


@router.post("", response_model=DatasetVersionCreateResponse, summary="Create a new dataset version")
def create_version(
    payload: DatasetVersionCreateRequest,
    admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DatasetVersionCreateResponse:
    logger.info("Creating dataset version name=%r version=%r admin=%s", payload.name, payload.version, admin.id)
    service = DatasetVersionService(db)
    try:
        version = service.create_version(
            name=payload.name,
            description=payload.description,
            version=payload.version,
            created_by=admin.id,
        )
    except DatasetVersionError as exc:
        logger.warning("Dataset version creation failed: %s", exc)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    logger.info("Dataset version created id=%s label=%s", version.id, version.version)
    return DatasetVersionCreateResponse(version=dataset_version_to_item(version))


@router.get(
    "/{version_id}",
    response_model=DatasetVersionDetailResponse,
    summary="Dataset version details",
)
def version_detail(
    version_id: str,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DatasetVersionDetailResponse:
    service = DatasetVersionService(db)
    version = service.get_version(version_id)
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset version not found.")

    source_ids: list[str] = []
    if version.source_upload_ids_json:
        try:
            source_ids = json.loads(version.source_upload_ids_json)
        except json.JSONDecodeError:
            source_ids = []

    return DatasetVersionDetailResponse(
        version=dataset_version_to_item(version),
        source_upload_ids=source_ids,
        download_links=service.download_links(version),
    )


@router.post(
    "/{version_id}/ready",
    response_model=DatasetVersionCreateResponse,
    summary="Mark a dataset version ready for training",
)
def mark_version_ready(
    version_id: str,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DatasetVersionCreateResponse:
    service = DatasetVersionService(db)
    try:
        version = service.mark_ready(version_id)
    except DatasetVersionError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return DatasetVersionCreateResponse(version=dataset_version_to_item(version))


@router.delete(
    "/{version_id}",
    summary="Delete a dataset version and its stored files",
)
def delete_version(
    version_id: str,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    service = DatasetVersionService(db)
    deleted = service.delete_version(version_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset version not found.")
    return {"success": True, "message": "Dataset version deleted."}
