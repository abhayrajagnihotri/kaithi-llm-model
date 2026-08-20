"""FastAPI application entry point — production Kaithi-to-Hindi platform."""

from __future__ import annotations

import logging
import logging.config
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.api.admin_mlops import router as admin_mlops_router
from backend.api.cloud_gpu import router as cloud_gpu_router
from backend.api.model_registry import router as model_registry_router
from backend.api.evaluation import router as evaluation_router
from backend.api.admin_users import router as admin_users_router
from backend.api.dataset_versions import router as dataset_versions_router
from backend.api.datasets import router as datasets_router
from backend.api.model import router as model_router
from backend.api.gpu_lifecycle import router as gpu_router
from backend.api.training import router as training_router
from backend.api.translate_prod import router as translate_prod_router
from backend.config.settings import get_settings
from backend.middleware.logging_middleware import StructuredLoggingMiddleware
from backend.middleware.metrics import MetricsMiddleware, metrics_endpoint, set_model_loaded
from backend.middleware.rate_limit import RateLimitMiddleware
from backend.models.database import SessionLocal
from backend.services.model_service import ModelService
from src.api.routes import health_router, ocr_router, translate_router

logging.config.dictConfig(
    {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "default": {
                "format": "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
                "datefmt": "%Y-%m-%dT%H:%M:%S",
            },
            "json": {
                "format": (
                    '{"time":"%(asctime)s","level":"%(levelname)s",'
                    '"logger":"%(name)s","message":"%(message)s"}'
                ),
                "datefmt": "%Y-%m-%dT%H:%M:%S",
            },
        },
        "handlers": {
            "console": {"class": "logging.StreamHandler", "formatter": "default"},
            "access": {"class": "logging.StreamHandler", "formatter": "json"},
        },
        "loggers": {
            "kaithi.access": {"level": "INFO", "handlers": ["access"], "propagate": False},
        },
        "root": {"level": "INFO", "handlers": ["console"]},
    }
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    logger.info("Kaithi production platform starting up.")
    from backend.utils.huggingface_auth import configure_huggingface_auth

    configure_huggingface_auth()
    settings = get_settings()

    db = SessionLocal()
    try:
        ModelService().bootstrap_from_registry(db)
        set_model_loaded(True)
    except Exception as exc:
        logger.warning("Model bootstrap failed (%s) — using defaults.", exc)
        set_model_loaded(False)
    finally:
        db.close()

    from src.api.dependencies.providers import get_ocr_service, get_translation_service

    if settings.resolved_storage_backend == "s3":
        from backend.services.storage import StorageError, check_storage_connection

        try:
            check_storage_connection()
            logger.info("Object storage connection verified.")
        except StorageError as exc:
            logger.error("Object storage connection failed: %s", exc)

    if settings.inference_simulation:
        logger.info("Simulation runtime — skipping ML model pre-warm.")
    else:
        try:
            get_ocr_service().load()
            get_translation_service()
            logger.info("Legacy ML services pre-warmed.")
        except Exception as exc:
            logger.warning("Legacy service pre-warm failed: %s", exc)

    yield
    logger.info("Kaithi production platform shutting down.")


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="Kaithi Production AI Platform",
        description="Kaithi OCR, translation, dataset collection, and training automation.",
        version="3.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.add_middleware(RateLimitMiddleware)
    application.add_middleware(MetricsMiddleware)
    application.add_middleware(StructuredLoggingMiddleware)

    @application.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content={"detail": str(exc)})

    @application.exception_handler(RuntimeError)
    async def runtime_error_handler(request: Request, exc: RuntimeError) -> JSONResponse:
        logger.error("RuntimeError at %s: %s", request.url.path, exc, exc_info=True)
        return JSONResponse(status_code=500, content={"detail": "An internal server error occurred."})

    @application.get("/", include_in_schema=False)
    def api_root() -> dict[str, str]:
        return {"status": "ok", "health": "/health", "docs": "/docs"}

    @application.get("/metrics", include_in_schema=False)
    def prometheus_metrics():
        return metrics_endpoint()

    application.include_router(health_router)
    application.include_router(ocr_router)
    application.include_router(translate_router)
    application.include_router(model_registry_router, prefix="/api")
    application.include_router(admin_mlops_router)
    application.include_router(cloud_gpu_router)
    application.include_router(evaluation_router, prefix="/api")
    application.include_router(admin_users_router, prefix="/api")
    # Register version routes before /datasets/{dataset_id} to avoid shadowing
    # GET /api/datasets/versions (dataset_id="versions" would match otherwise).
    application.include_router(dataset_versions_router, prefix="/api")
    application.include_router(datasets_router, prefix="/api")
    application.include_router(training_router, prefix="/api")
    application.include_router(gpu_router, prefix="/api")
    application.include_router(translate_prod_router, prefix="/api")
    application.include_router(model_router, prefix="/api")

    return application


app: FastAPI = create_app()
