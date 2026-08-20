"""GET /health — liveness and readiness endpoint."""

import logging

from fastapi import APIRouter

from backend.config.settings import get_settings
from backend.services.storage import StorageError, check_storage_connection
from src.api.dependencies import providers
from src.api.schemas.health_schema import ComponentHealth, HealthResponse, ServiceStatus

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
def health_check() -> HealthResponse:
    """Return liveness status without eagerly loading heavy ML models."""
    settings = get_settings()
    components: dict[str, ComponentHealth] = {
        "ocr_service": _probe_optional_service(providers._ocr_service, "ocr_service"),
        "translation_service": _probe_optional_service(
            providers._translation_service,
            "translation_service",
        ),
        "storage": _probe_storage(),
    }

    if settings.inference_simulation:
        for name in ("ocr_service", "translation_service"):
            if components[name].detail and "lazy" in components[name].detail:
                components[name] = ComponentHealth(
                    status=ServiceStatus.OK,
                    detail="simulation mode",
                )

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


def _probe_optional_service(service, name: str) -> ComponentHealth:
    """Report readiness without constructing heavy ML singletons on first probe."""
    if service is None:
        return ComponentHealth(status=ServiceStatus.OK, detail=f"{name} lazy (not loaded)")
    if service.is_ready:
        return ComponentHealth(status=ServiceStatus.OK)
    logger.warning("Component '%s' reported not-ready.", name)
    return ComponentHealth(
        status=ServiceStatus.UNAVAILABLE,
        detail=f"{name} is not ready.",
    )
