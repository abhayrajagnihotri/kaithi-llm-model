"""FastAPI application entry point.

Start the server::

    uvicorn src.api.main:app --host 0.0.0.0 --port 8000 --reload

OpenAPI docs are available at:
    http://localhost:8000/docs      (Swagger UI)
    http://localhost:8000/redoc     (ReDoc)
"""

import logging
import logging.config
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.routes import health_router, ocr_router, translate_router

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.config.dictConfig({
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "default": {
            "format": "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            "datefmt": "%Y-%m-%dT%H:%M:%S",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "default",
        },
    },
    "root": {
        "level": "INFO",
        "handlers": ["console"],
    },
})

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lifespan — startup / shutdown hooks
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Manage application lifecycle events.

    Runs startup logic before the first request is served and teardown logic
    after the last request completes.  All service singletons are lazily
    initialised on first access via the dependency providers, so no explicit
    pre-warming is required here unless you want to fail fast at startup.

    Args:
        application: The FastAPI application instance.
    """
    logger.info("Kaithi OCR & Translation API starting up.")

    # Pre-warm services so the first request isn't penalised with a cold
    # model load and /health reports accurate readiness.  Failures here are
    # logged but non-fatal — services also load lazily on first use.
    from src.api.dependencies.providers import (
        get_ocr_service,
        get_pipeline_service,
        get_translation_service,
    )

    try:
        get_ocr_service().load()
        get_translation_service()
        get_pipeline_service()
        logger.info("Services pre-warmed successfully.")
    except Exception as exc:  # noqa: BLE001 — startup must not crash on warm-up
        logger.warning(
            "Service pre-warm failed (%s); falling back to lazy loading.", exc
        )

    yield

    logger.info("Kaithi OCR & Translation API shutting down.")


# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application.

    Returns:
        A fully configured :class:`FastAPI` instance.
    """
    application = FastAPI(
        title="Kaithi OCR & Translation API",
        description=(
            "Production API for extracting Kaithi script text from manuscript "
            "images (OCR) and translating it to Hindi using a Llama-based LLM."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    _register_middleware(application)
    _register_exception_handlers(application)
    _register_routers(application)

    return application


# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------


def _register_middleware(application: FastAPI) -> None:
    """Attach middleware to the application.

    Args:
        application: The FastAPI instance to configure.
    """
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],      # Restrict in production via env config.
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


# ---------------------------------------------------------------------------
# Exception handlers
# ---------------------------------------------------------------------------


def _register_exception_handlers(application: FastAPI) -> None:
    """Register global exception handlers.

    Args:
        application: The FastAPI instance to configure.
    """

    @application.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
        logger.warning("Unhandled ValueError at %s: %s", request.url.path, exc)
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": str(exc)},
        )

    @application.exception_handler(RuntimeError)
    async def runtime_error_handler(request: Request, exc: RuntimeError) -> JSONResponse:
        logger.error(
            "Unhandled RuntimeError at %s: %s", request.url.path, exc, exc_info=True
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An internal server error occurred."},
        )

    @application.exception_handler(Exception)
    async def generic_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.critical(
            "Unhandled exception at %s: %s", request.url.path, exc, exc_info=True
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An unexpected error occurred."},
        )


# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------


def _register_routers(application: FastAPI) -> None:
    """Mount all route modules onto the application.

    Args:
        application: The FastAPI instance to configure.
    """
    application.include_router(health_router)
    application.include_router(ocr_router)
    application.include_router(translate_router)


# ---------------------------------------------------------------------------
# Module-level app instance (used by uvicorn / gunicorn)
# ---------------------------------------------------------------------------

app: FastAPI = create_app()
