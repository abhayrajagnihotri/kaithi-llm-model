"""Pydantic schemas for the health-check endpoint."""

from enum import Enum

from pydantic import BaseModel, Field


class ServiceStatus(str, Enum):
    """Possible liveness states for an individual service component."""

    OK = "ok"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


class ComponentHealth(BaseModel):
    """Health snapshot for a single system component.

    Attributes:
        status: Current liveness state.
        detail: Optional human-readable note (e.g. error message or version).
    """

    status: ServiceStatus
    detail: str | None = Field(default=None)


class HealthResponse(BaseModel):
    """Response returned by GET /health.

    Attributes:
        status: Aggregate system status — ``ok`` only when all components are ok.
        version: Application version string.
        components: Per-component health breakdown.
    """

    status: ServiceStatus = Field(
        ...,
        description="Aggregate system status.",
    )
    version: str = Field(
        ...,
        description="Application version.",
        examples=["1.0.0"],
    )
    components: dict[str, ComponentHealth] = Field(
        default_factory=dict,
        description="Per-component health details keyed by component name.",
    )

    model_config = {"json_schema_extra": {"example": {
        "status": "ok",
        "version": "1.0.0",
        "components": {
            "ocr_service": {"status": "ok", "detail": None},
            "translation_service": {"status": "ok", "detail": None},
        },
    }}}
