"""Route package — exposes all APIRouter instances for registration in main.py."""

from src.api.routes.health import router as health_router
from src.api.routes.ocr import router as ocr_router
from src.api.routes.translate import router as translate_router

__all__ = ["health_router", "ocr_router", "translate_router"]
