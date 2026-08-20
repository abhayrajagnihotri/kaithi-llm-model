"""Admin-controlled model lifecycle — approve, deploy, archive."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.model_registry import (
    ACTIVE_DEPLOYED_STATUSES,
    ModelRegistry,
    ModelRegistryStatus,
)
from backend.services.model_registry_service import ModelRegistryService
from backend.services.model_server import get_model_server

logger = logging.getLogger(__name__)

APPROVABLE_STATUSES = {
    ModelRegistryStatus.EVALUATION_COMPLETED,
    ModelRegistryStatus.NEEDS_REVIEW,
}


class ModelLifecycleError(Exception):
    """Raised when a lifecycle transition is invalid."""


class ModelLifecycleService:
    def __init__(self) -> None:
        self._registry = ModelRegistryService()
        self._server = get_model_server()

    def approve_model(self, db: Session, model_id: str) -> ModelRegistry:
        model = self._require_model(db, model_id)

        if model.status not in APPROVABLE_STATUSES:
            raise ModelLifecycleError(
                f"Model cannot be approved from status '{model.status.value}'. "
                "Only evaluated models (EVALUATION_COMPLETED or NEEDS_REVIEW) can be approved."
            )
        if not model.evaluation_report_path:
            raise ModelLifecycleError(
                "Model has no evaluation report. Run evaluation before approving."
            )

        model.status = ModelRegistryStatus.APPROVED
        model.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(model)
        logger.info("Model %s v%s approved by admin.", model.model_name, model.version)
        return model

    def deploy_model(self, db: Session, model_id: str) -> ModelRegistry:
        model = self._require_model(db, model_id)

        if model.status != ModelRegistryStatus.APPROVED:
            raise ModelLifecycleError(
                f"Only APPROVED models can be deployed (current status={model.status.value})."
            )
        if not model.path:
            raise ModelLifecycleError("Model has no checkpoint path.")

        now = datetime.now(timezone.utc)
        for existing in db.scalars(
            select(ModelRegistry).where(
                ModelRegistry.model_name == model.model_name,
                ModelRegistry.status.in_(tuple(ACTIVE_DEPLOYED_STATUSES)),
            )
        ):
            existing.status = ModelRegistryStatus.ARCHIVED
            existing.deployed_at = None
            existing.updated_at = now

        model.status = ModelRegistryStatus.DEPLOYED
        model.deployed_at = now
        model.updated_at = now
        model.deployment_status = "DEPLOYED"
        db.commit()
        db.refresh(model)

        reload_ok = self._server.reload_model(
            model_path=model.path,
            model_name=model.model_name,
            version=model.version,
            accuracy=model.accuracy,
            created_at=model.created_at,
            registry_id=model.id,
        )
        if not reload_ok:
            raise ModelLifecycleError("Model server reload failed after deploy.")
        if not self._server.is_ready:
            raise ModelLifecycleError("Model server health check failed — model not loaded.")
        logger.info(
            "Deployed model %s v%s — previous active models archived.",
            model.model_name,
            model.version,
        )
        return model

    def archive_model(self, db: Session, model_id: str) -> ModelRegistry:
        model = self._require_model(db, model_id)

        if model.status == ModelRegistryStatus.ARCHIVED:
            raise ModelLifecycleError("Model is already archived.")

        was_deployed = model.status in ACTIVE_DEPLOYED_STATUSES
        now = datetime.now(timezone.utc)
        model.status = ModelRegistryStatus.ARCHIVED
        model.deployed_at = None
        model.updated_at = now
        db.commit()
        db.refresh(model)

        if was_deployed:
            logger.warning(
                "Archived active model %s v%s — production slot is now empty.",
                model.model_name,
                model.version,
            )
        else:
            logger.info("Archived model %s v%s.", model.model_name, model.version)
        return model

    def get_active_model(self, db: Session, model_name: str | None = None) -> ModelRegistry | None:
        if model_name:
            return self._registry.get_deployed_model(db, model_name)
        return db.scalars(
            select(ModelRegistry)
            .where(ModelRegistry.status.in_(tuple(ACTIVE_DEPLOYED_STATUSES)))
            .order_by(ModelRegistry.deployed_at.desc(), ModelRegistry.created_at.desc())
        ).first()

    @staticmethod
    def _require_model(db: Session, model_id: str) -> ModelRegistry:
        model = db.get(ModelRegistry, model_id)
        if model is None:
            raise ModelLifecycleError("Model not found.")
        return model
