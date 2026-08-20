"""Production translation API routes."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from typing import Literal, Optional

from backend.api.auth import AuthUser, get_current_user
from backend.middleware.metrics import record_translation
from backend.models.database import get_db
from backend.models.translation_history import TranslationInputType
from backend.services.inference_service import InferenceError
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


class TranslateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=8000)


class TranslateResponse(BaseModel):
    input: str
    translation: str
    model_version: str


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
    input_type: Optional[Literal["IMAGE", "TEXT", "BOTH"]] = None
    kaithi_text: Optional[str] = None
    ocr_text: Optional[str] = None
    hindi_text: Optional[str] = None
    model_version: Optional[str] = None
    error: Optional[str] = None


@router.post(
    "",
    response_model=TranslateResponse,
    summary="Translate Kaithi text using the deployed production model",
)
def translate_production(
    payload: TranslateRequest,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ProductionTranslationService = Depends(get_production_translation_service),
) -> TranslateResponse | JSONResponse:
    try:
        result = service.translate_text(db, payload.text, user_id=user.id)
        record_translation("text", True)
        return TranslateResponse(
            input=result.kaithi_text,
            translation=result.hindi_text,
            model_version=result.model_version,
        )
    except InferenceError as exc:
        record_translation("text", False)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"error": str(exc)},
        )
    except ValueError as exc:
        record_translation("text", False)
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"error": str(exc)},
        )
    except Exception as exc:
        record_translation("text", False)
        logger.exception("Production translation failed")
        raise HTTPException(status_code=500, detail="Translation failed.") from exc


@router.post(
    "/text",
    response_model=TranslateTextResponse,
    summary="Translate Kaithi text to Hindi (production)",
)
def translate_text_production(
    payload: TranslateTextRequest,
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ProductionTranslationService = Depends(get_production_translation_service),
) -> TranslateTextResponse | JSONResponse:
    try:
        result = service.translate_text(db, payload.kaithi_text, user_id=user.id)
        record_translation("text", True)
        return TranslateTextResponse(
            kaithi_text=result.kaithi_text,
            hindi_text=result.hindi_text,
            model_version=result.model_version,
        )
    except InferenceError as exc:
        record_translation("text", False)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=TranslateTextResponse(
                success=False,
                kaithi_text=payload.kaithi_text,
                hindi_text="",
                model_version="",
                error=str(exc),
            ).model_dump(),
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
    image: Optional[UploadFile] = File(None, description="Optional Kaithi manuscript image"),
    kaithi_text: Optional[str] = Form(None, description="Optional Kaithi Unicode text"),
    user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ProductionTranslationService = Depends(get_production_translation_service),
) -> TranslateImageResponse | JSONResponse:
    try:
        result = await service.translate_combined(
            db,
            image=image,
            kaithi_text=kaithi_text,
            user_id=user.id,
        )
        record_translation(result.input_type.value.lower(), True)
        return TranslateImageResponse(
            input_type=result.input_type.value,
            kaithi_text=result.kaithi_text,
            ocr_text=result.ocr_text,
            hindi_text=result.hindi_text,
            model_version=result.model_version,
        )
    except InferenceError as exc:
        record_translation("image", False)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=TranslateImageResponse(success=False, error=str(exc)).model_dump(),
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
