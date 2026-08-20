"""Registry-backed inference — serve only admin-deployed models."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config.settings import get_settings
from backend.models.inference_log import InferenceLog, InferenceStatus
from backend.models.model_registry import ACTIVE_DEPLOYED_STATUSES, ModelRegistry
from backend.services.model_registry_service import ModelRegistryService
from backend.services.model_server import get_model_server

logger = logging.getLogger(__name__)


class InferenceError(Exception):
    """Raised when inference cannot run."""


@dataclass(frozen=True)
class InferenceResponse:
    input_text: str
    translation: str
    model_version: str
    model_name: str


class InferenceService:
    def __init__(self) -> None:
        self._registry = ModelRegistryService()
        self._server = get_model_server()

    def translate(
        self,
        db: Session,
        text: str,
        *,
        user_id: Optional[str] = None,
    ) -> InferenceResponse:
        cleaned = text.strip()
        if not cleaned:
            raise InferenceError("Input text must not be empty.")
        if len(cleaned) > 8000:
            raise InferenceError("Input text exceeds 8000 characters.")

        deployed = self._get_deployed_model(db)
        started = time.perf_counter()

        try:
            self._server.ensure_loaded(deployed)
            hindi = self._server.predict(cleaned)
            elapsed_ms = (time.perf_counter() - started) * 1000
            self._log_inference(
                db,
                user_id=user_id,
                model=deployed,
                input_length=len(cleaned),
                output_length=len(hindi),
                status=InferenceStatus.SUCCESS,
                response_time_ms=elapsed_ms,
            )
            return InferenceResponse(
                input_text=cleaned,
                translation=hindi,
                model_version=deployed.model_name,
                model_name=deployed.model_name,
            )
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - started) * 1000
            self._log_inference(
                db,
                user_id=user_id,
                model=deployed,
                input_length=len(cleaned),
                output_length=0,
                status=InferenceStatus.ERROR,
                response_time_ms=elapsed_ms,
                error_message=str(exc),
            )
            raise

    def _get_deployed_model(self, db: Session) -> ModelRegistry:
        settings = get_settings()
        deployed = self._registry.get_deployed_model(db, settings.model_name)
        if deployed is None:
            deployed = db.scalars(
                select(ModelRegistry)
                .where(ModelRegistry.status.in_(tuple(ACTIVE_DEPLOYED_STATUSES)))
                .order_by(ModelRegistry.deployed_at.desc(), ModelRegistry.created_at.desc())
            ).first()

        if deployed is None:
            raise InferenceError(
                "No trained model deployed. An admin must complete training and deploy a model first."
            )
        if not deployed.path:
            raise InferenceError("Deployed model has no checkpoint path configured.")
        return deployed

    @staticmethod
    def _log_inference(
        db: Session,
        *,
        user_id: Optional[str],
        model: ModelRegistry,
        input_length: int,
        output_length: int,
        status: InferenceStatus,
        response_time_ms: float,
        error_message: Optional[str] = None,
    ) -> None:
        entry = InferenceLog(
            user_id=user_id,
            model_registry_id=model.id,
            model_name=model.model_name,
            model_version=model.version,
            input_length=input_length,
            output_length=output_length,
            status=status,
            error_message=error_message,
            response_time_ms=round(response_time_ms, 2),
        )
        db.add(entry)
        db.commit()
        logger.info(
            "inference %s model=%s v=%s in=%d out=%d ms=%.1f",
            status.value,
            model.model_name,
            model.version,
            input_length,
            output_length,
            response_time_ms,
        )
