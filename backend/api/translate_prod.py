"""Production translation API routes."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import Optional

from backend.api.auth import AuthUser, get_current_user
from backend.middleware.metrics import record_translation
from backend.services.translation_service import ProductionTranslationService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/translate", tags=["Production Translation"])

_service: ProductionTranslationService | None = None


def get_production_translation_service() -> ProductionTranslationService:
    global _service
    if _service is None:
        _service = ProductionTranslationService()
        _service.warm_up()
    return _service


class TranslateTextRequest(BaseModel):
    kaithi_text: str = Field(..., min_length=1, max_length=8000)


class TranslateTextResponse(BaseModel):
    success: bool = True
    kaithi_text: str
    hindi_text: str
    model_version: str
    error: Optional[str] = None


class TranslateImageResponse(BaseModel):
    success: bool = True
    ocr_text: Optional[str] = None
    hindi_text: Optional[str] = None
    model_version: Optional[str] = None
    error: Optional[str] = None


@router.post(
    "/text",
    response_model=TranslateTextResponse,
    summary="Translate Kaithi text to Hindi (production)",
)
def translate_text_production(
    payload: TranslateTextRequest,
    user: AuthUser = Depends(get_current_user),
    service: ProductionTranslationService = Depends(get_production_translation_service),
) -> TranslateTextResponse | JSONResponse:
    try:
        result = service.translate_text(payload.kaithi_text)
        record_translation("text", True)
        return TranslateTextResponse(
            kaithi_text=result.kaithi_text,
            hindi_text=result.hindi_text,
            model_version=result.model_version,
        )
    except ValueError as exc:
        record_translation("text", False)
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=TranslateTextResponse(
                success=False,
                kaithi_text=payload.kaithi_text,
                hindi_text="",
                model_version="",
                error=str(exc),
            ).model_dump(),
        )
    except Exception as exc:
        record_translation("text", False)
        logger.exception("Production text translation failed")
        raise HTTPException(status_code=500, detail="Translation failed.") from exc


@router.post(
    "/image",
    response_model=TranslateImageResponse,
    summary="OCR + translate Kaithi image to Hindi (production)",
)
async def translate_image_production(
    image: UploadFile = File(..., description="Kaithi manuscript image"),
    user: AuthUser = Depends(get_current_user),
    service: ProductionTranslationService = Depends(get_production_translation_service),
) -> TranslateImageResponse | JSONResponse:
    try:
        result = await service.translate_image(image)
        record_translation("image", True)
        return TranslateImageResponse(
            ocr_text=result.ocr_text,
            hindi_text=result.hindi_text,
            model_version=result.model_version,
        )
    except ValueError as exc:
        record_translation("image", False)
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=TranslateImageResponse(success=False, error=str(exc)).model_dump(),
        )
    except Exception as exc:
        record_translation("image", False)
        logger.exception("Production image translation failed")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=TranslateImageResponse(
                success=False,
                error="OCR or translation pipeline failed.",
            ).model_dump(),
        )
