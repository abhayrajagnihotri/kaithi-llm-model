"""FastAPI dependency providers.

All application-scoped singletons are constructed here once at startup and
exposed as FastAPI ``Depends()`` callables.  Routes import *only* from this
module — never from service or domain modules directly — keeping the
dependency graph explicit and testable.

Usage in a route::

    from fastapi import Depends
    from src.api.dependencies.providers import get_ocr_service

    @router.post("/ocr")
    async def ocr(
        service: OCRService = Depends(get_ocr_service),
    ) -> OCRResponse:
        ...
"""

import logging

from src.api.services.ocr_service import OCRService
from src.api.services.pipeline_service import PipelineService
from src.api.services.translation_service import TranslationService

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Singleton instances — created once when this module is first imported.
# ---------------------------------------------------------------------------

_ocr_service: OCRService | None = None
_translation_service: TranslationService | None = None
_pipeline_service: PipelineService | None = None


def _get_or_create_ocr() -> OCRService:
    global _ocr_service
    if _ocr_service is None:
        logger.info("Creating OCRService singleton.")
        _ocr_service = OCRService()
    return _ocr_service


def _get_or_create_translation() -> TranslationService:
    global _translation_service
    if _translation_service is None:
        logger.info("Creating TranslationService singleton.")
        _translation_service = TranslationService(
            ocr_service=_get_or_create_ocr(),
        )
    return _translation_service


def _get_or_create_pipeline() -> PipelineService:
    global _pipeline_service
    if _pipeline_service is None:
        logger.info("Creating PipelineService singleton.")
        _pipeline_service = PipelineService(
            ocr_service=_get_or_create_ocr(),
            translation_service=_get_or_create_translation(),
        )
    return _pipeline_service


# ---------------------------------------------------------------------------
# FastAPI Depends callables
# ---------------------------------------------------------------------------


def get_ocr_service() -> OCRService:
    """Provide the shared :class:`~src.api.services.ocr_service.OCRService` instance.

    Returns:
        Application-scoped OCRService singleton.
    """
    return _get_or_create_ocr()


def get_translation_service() -> TranslationService:
    """Provide the shared :class:`~src.api.services.translation_service.TranslationService` instance.

    Returns:
        Application-scoped TranslationService singleton.
    """
    return _get_or_create_translation()


def get_pipeline_service() -> PipelineService:
    """Provide the shared :class:`~src.api.services.pipeline_service.PipelineService` instance.

    Returns:
        Application-scoped PipelineService singleton.
    """
    return _get_or_create_pipeline()
