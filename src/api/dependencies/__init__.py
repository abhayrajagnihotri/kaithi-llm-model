"""Dependencies package."""

from src.api.dependencies.providers import (
    get_ocr_service,
    get_pipeline_service,
    get_translation_service,
)

__all__ = ["get_ocr_service", "get_translation_service", "get_pipeline_service"]
