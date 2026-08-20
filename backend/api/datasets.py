"""Dataset collection & management API routes."""

from __future__ import annotations

import logging

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from backend.api.auth import AuthUser, get_current_user, require_admin
from backend.models.database import get_db
from backend.services.dataset_service import DatasetService
from backend.services.storage import public_storage_reference
from backend.api.schemas import (
    DatasetDetailResponse,
    DatasetListResponse,
    DatasetStatisticsResponse,
    DatasetUploadResponse,
    GeneratedDatasetResponse,
    ProcessingQueueResponse,
    ProcessingStatsResponse,
    dataset_to_detail,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/datasets", tags=["Datasets"])


@router.post(
    "/upload",
    response_model=DatasetUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a dataset file",
)
async def upload_dataset(
    upload_mode: str = Form(
        default="separate",
        description="Upload workflow: separate Kaithi/Hindi inputs or a combined file",
    ),
    file: Optional[UploadFile] = File(
        default=None,
        description="Kaithi script file, or combined Kaithi + Hindi file",
    ),
    hindi_file: Optional[UploadFile] = File(
        default=None,
        description="Optional Hindi reference file (separate upload mode only)",
    ),
    language: str = Form(default="kaithi"),
    kaithi_text: Optional[str] = Form(default=None, description="Kaithi text transcript"),
    hindi_text: Optional[str] = Form(default=None, description="Hindi translation reference"),
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    content_length: Optional[int] = Header(default=None, alias="Content-Length"),
) -> DatasetUploadResponse | JSONResponse:
    logger.info(
        "POST /api/datasets/upload user=%s mode=%s file=%s hindi_file=%s",
        user.id,
        upload_mode,
        file.filename if file else None,
        hindi_file.filename if hindi_file else None,
    )
    service = DatasetService(db)
    result = await service.upload_dataset(
        user_id=user.id,
        file=file,
        hindi_file=hindi_file,
        language=language,
        upload_mode=upload_mode,
        kaithi_text=kaithi_text,
        hindi_text=hindi_text,
        content_length=content_length,
    )

    if not result.success:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=DatasetUploadResponse(
                success=False,
                error=result.error,
                message=result.message,
            ).model_dump(),
        )

    return DatasetUploadResponse(
        success=True,
        dataset_id=result.dataset_id,
        status=result.status,
        file_url=result.file_url,
        message=result.message,
    )


@router.get(
    "",
    response_model=DatasetListResponse,
    summary="List current user's datasets",
)
def list_datasets(
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DatasetListResponse:
    service = DatasetService(db)
    datasets = service.list_user_datasets(user.id)
    return DatasetListResponse(
        success=True,
        datasets=[dataset_to_detail(d) for d in datasets],
    )


@router.get(
    "/statistics",
    response_model=DatasetStatisticsResponse,
    summary="Dataset upload statistics",
)
def dataset_statistics(
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DatasetStatisticsResponse:
    service = DatasetService(db)
    stats = service.get_statistics(user.id)
    return DatasetStatisticsResponse(success=True, **stats.__dict__)


@router.get(
    "/admin/export-stats",
    summary="Admin monitoring — export statistics for training-ready datasets",
)
def admin_export_stats(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    service = DatasetService(db)
    return {"success": True, "stats": service.get_export_statistics()}


@router.get(
    "/admin/export-records",
    summary="Admin monitoring — export records for training-ready datasets",
)
def admin_export_records(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    service = DatasetService(db)
    records = [
        {
            "file_url": public_storage_reference(
                file_path=dataset.file_path,
                file_url=dataset.file_url,
                storage_provider=dataset.storage_provider,
            ),
            "file_path": dataset.file_path,
            "file_name": dataset.file_name,
            "language": dataset.language,
            "validation_score": dataset.validation_score,
            "score": getattr(dataset, "score", None),
            "upload_status": getattr(dataset, "upload_status", None),
            "status": dataset.status.value,
        }
        for dataset in service.list_exportable_datasets()
    ]
    return {"success": True, "records": records}


@router.get(
    "/admin/processing-queue",
    response_model=ProcessingQueueResponse,
    summary="Admin dashboard — processing queue counts (pending/processing/completed/failed)",
)
def admin_processing_queue(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ProcessingQueueResponse:
    service = DatasetService(db)
    return ProcessingQueueResponse(success=True, **service.get_processing_queue())


@router.get(
    "/admin/processing-stats",
    response_model=ProcessingStatsResponse,
    summary="Admin dashboard — aggregated dataset statistics",
)
def admin_processing_stats(
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ProcessingStatsResponse:
    service = DatasetService(db)
    return ProcessingStatsResponse(success=True, **service.get_processing_statistics())


@router.post(
    "/admin/generate-training-dataset",
    response_model=GeneratedDatasetResponse,
    summary="Admin — build train/validation/test splits and upload to processed/datasets",
)
def admin_generate_training_dataset(
    version: Optional[str] = Form(default=None),
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> GeneratedDatasetResponse | JSONResponse:
    service = DatasetService(db)
    try:
        generated = service.generate_training_dataset(version=version)
    except ValueError as exc:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=GeneratedDatasetResponse(
                success=False, version="", error=str(exc)
            ).model_dump(),
        )
    payload = generated.to_dict()
    return GeneratedDatasetResponse(
        success=True,
        version=payload["version"],
        counts=payload["counts"],
        paths=payload["paths"],
    )


_RESERVED_DATASET_IDS = frozenset({"versions", "statistics", "upload"})


@router.get(
    "/{dataset_id}",
    response_model=DatasetDetailResponse,
    summary="Get dataset details",
)
def get_dataset(
    dataset_id: str,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DatasetDetailResponse:
    if dataset_id in _RESERVED_DATASET_IDS or dataset_id.startswith("admin"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    service = DatasetService(db)
    dataset = service.get_dataset(dataset_id, user.id)
    if dataset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    return DatasetDetailResponse(success=True, dataset=dataset_to_detail(dataset))
