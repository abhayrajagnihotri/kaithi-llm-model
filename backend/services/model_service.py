"""Model lifecycle — registry integration, deployment, rollback."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config.settings import get_settings
from backend.models.model_registry import (
    ACTIVE_DEPLOYED_STATUSES,
    ModelRegistry,
    ModelRegistryStatus,
)
from backend.services.model_registry_service import ModelRegistryService
from backend.services.model_server import get_model_server

logger = logging.getLogger(__name__)


class ModelService:
    """Manage production model versions and hot-reload the model server."""

    def __init__(self) -> None:
        self._registry = ModelRegistryService()
        self._server = get_model_server()

    def bootstrap_from_registry(self, db: Session) -> Optional[ModelRegistry]:
        """Load the current deployed model from registry at startup."""
        settings = get_settings()
        entry = self._registry.get_deployed_model(db, settings.model_name)
        if entry is None:
            logger.info("No deployed model in registry — loading default configuration.")
            self._server.load_model(
                model_name=settings.model_name,
                version=settings.model_version,
            )
            return None

        self._server.ensure_loaded(entry)
        logger.info(
            "Bootstrapped deployed model %s v%s (accuracy=%.2f)",
            entry.model_name,
            entry.version,
            entry.accuracy,
        )
        return entry

    def get_current_version(self, db: Session) -> dict:
        info = self._server.get_version_info()
        entry = self._registry.get_deployed_model(db, info.model_name)
        return {
            "model_name": info.model_name,
            "version": info.version,
            "accuracy": info.accuracy or (entry.accuracy if entry else None),
            "created_at": (
                info.created_at.isoformat()
                if info.created_at
                else (entry.created_at.isoformat() if entry else None)
            ),
            "path": info.path or (entry.path if entry else None),
            "device": info.device,
            "loaded": info.loaded,
            "status": entry.status.value if entry else "DEFAULT",
        }

    def deploy_if_better(self, db: Session, candidate: ModelRegistry) -> bool:
        """Legacy helper — no longer auto-called. Use ModelLifecycleService.deploy_model."""
        current = self._registry.get_deployed_model(db, candidate.model_name)
        if current and candidate.accuracy <= current.accuracy:
            logger.info(
                "Skipping deploy — candidate accuracy %.2f <= deployed %.2f",
                candidate.accuracy,
                current.accuracy,
            )
            candidate.status = ModelRegistryStatus.ARCHIVED
            db.commit()
            return False

        now = datetime.now(timezone.utc)
        if current:
            current.status = ModelRegistryStatus.ARCHIVED
            current.deployed_at = None

        candidate.status = ModelRegistryStatus.DEPLOYED
        candidate.deployed_at = now
        candidate.updated_at = now
        db.commit()
        db.refresh(candidate)

        reloaded = self._server.reload_model(
            model_path=candidate.path,
            model_name=candidate.model_name,
            version=candidate.version,
            accuracy=candidate.accuracy,
            created_at=candidate.created_at,
        )
        logger.info(
            "Deployed model %s v%s (accuracy=%.2f, reloaded=%s)",
            candidate.model_name,
            candidate.version,
            candidate.accuracy,
            reloaded,
        )
        return True

    def rollback_model(self, db: Session, *, model_name: Optional[str] = None) -> ModelRegistry:
        """Rollback to the best archived model with highest accuracy."""
        settings = get_settings()
        name = model_name or settings.model_name

        archived = list(
            db.scalars(
                select(ModelRegistry)
                .where(
                    ModelRegistry.model_name == name,
                    ModelRegistry.status == ModelRegistryStatus.ARCHIVED,
                )
                .order_by(ModelRegistry.accuracy.desc(), ModelRegistry.created_at.desc())
            )
        )
        if not archived:
            raise ValueError("No archived model available for rollback.")

        candidate = archived[0]
        now = datetime.now(timezone.utc)
        current = self._registry.get_deployed_model(db, name)
        if current:
            current.status = ModelRegistryStatus.ARCHIVED
            current.deployed_at = None
            current.updated_at = now

        candidate.status = ModelRegistryStatus.DEPLOYED
        candidate.deployed_at = now
        candidate.updated_at = now
        db.commit()
        db.refresh(candidate)

        self._server.reload_model(
            model_path=candidate.path,
            model_name=candidate.model_name,
            version=candidate.version,
            accuracy=candidate.accuracy,
            created_at=candidate.created_at,
        )
        logger.warning(
            "Rolled back to model %s v%s (accuracy=%.2f)",
            candidate.model_name,
            candidate.version,
            candidate.accuracy,
        )
        return candidate
