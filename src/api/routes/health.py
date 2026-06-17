"""GET /health — liveness and readiness endpoint."""

import logging

from fastapi import APIRouter, Depends

from backend.config.settings import get_settings
from backend.services.storage import StorageError, check_storage_connection
from src.api.dependencies.providers import get_ocr_service, get_translation_service
from src.api.schemas.health_schema import ComponentHealth, HealthResponse, ServiceStatus
from src.api.services.ocr_service import OCRService
from src.api.services.translation_service import TranslationService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])

_APP_VERSION = "1.0.0"


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check",
    description=(
        "Returns the liveness status of the API and its downstream services. "
        "Aggregate status is ``ok`` only when all components report ``ok``."
    ),
)
def health_check(
    ocr_service: OCRService = Depends(get_ocr_service),
    translation_service: TranslationService = Depends(get_translation_service),
) -> HealthResponse:
    """Return liveness status for the API and all service components.

    Args:
        ocr_service: Injected OCR service singleton.
        translation_service: Injected translation service singleton.

    Returns:
        :class:`~src.api.schemas.health_schema.HealthResponse` with per-component detail.
    """
    components: dict[str, ComponentHealth] = {
        "ocr_service": _probe(ocr_service.is_ready, "ocr_service"),
        "translation_service": _probe(translation_service.is_ready, "translation_service"),
        "storage": _probe_storage(),
    }

    aggregate = (
        ServiceStatus.OK
        if all(c.status == ServiceStatus.OK for c in components.values())
        else ServiceStatus.DEGRADED
    )

    logger.debug("Health check → aggregate='%s'", aggregate.value)
    return HealthResponse(
        status=aggregate,
        version=_APP_VERSION,
        components=components,
    )


def _probe_storage() -> ComponentHealth:
    settings = get_settings()
    try:
        check_storage_connection()
    except StorageError as exc:
        logger.warning("Storage health check failed: %s", exc)
        return ComponentHealth(status=ServiceStatus.UNAVAILABLE, detail=str(exc))

    return ComponentHealth(status=ServiceStatus.OK, detail=f"backend={settings.storage_backend}")


def _probe(is_ready: bool, name: str) -> ComponentHealth:
    """Build a :class:`ComponentHealth` from a boolean readiness flag.

    Args:
        is_ready: ``True`` if the component considers itself healthy.
        name: Component name used in log messages.

    Returns:
        A :class:`ComponentHealth` instance.
    """
    if is_ready:
        return ComponentHealth(status=ServiceStatus.OK)
    logger.warning("Component '%s' reported not-ready.", name)
    return ComponentHealth(
        status=ServiceStatus.UNAVAILABLE,
        detail=f"{name} is not ready.",
    )
