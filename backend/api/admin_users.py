"""Admin user activity API — dataset and training stats by user."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.api.auth import AuthUser, require_admin
from backend.models.database import get_db
from backend.services.admin_user_service import AdminUserService, UserActivitySummary

router = APIRouter(prefix="/admin/users", tags=["Admin Users"])


class UserUploadItem(BaseModel):
    id: str
    file_name: str
    upload_date: str
    status: str
    processing_status: str | None = None


class UserActivityResponse(BaseModel):
    success: bool = True
    total_uploads: int = 0
    processing: int = 0
    ready_for_training: int = 0
    failed: int = 0
    used_for_training: int = 0
    training_jobs_created: int = 0
    last_activity: str | None = None
    uploads: list[UserUploadItem] = Field(default_factory=list)


def _activity_to_response(activity: UserActivitySummary) -> UserActivityResponse:
    return UserActivityResponse(
        total_uploads=activity.total_uploads,
        processing=activity.processing,
        ready_for_training=activity.ready_for_training,
        failed=activity.failed,
        used_for_training=activity.used_for_training,
        training_jobs_created=activity.training_jobs_created,
        last_activity=activity.last_activity.isoformat() if activity.last_activity else None,
        uploads=[
            UserUploadItem(
                id=upload.id,
                file_name=upload.file_name,
                upload_date=upload.upload_date.isoformat(),
                status=upload.status,
                processing_status=upload.processing_status,
            )
            for upload in activity.uploads
        ],
    )


@router.get(
    "/{user_id}/activity",
    response_model=UserActivityResponse,
    summary="Admin — user upload and training activity",
)
def admin_user_activity(
    user_id: str,
    _admin: AuthUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserActivityResponse:
    service = AdminUserService(db)
    return _activity_to_response(service.get_user_activity(user_id))
