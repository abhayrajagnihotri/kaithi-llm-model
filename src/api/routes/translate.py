"""POST /translate and POST /translate-image route definitions."""

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse

from src.api.dependencies.providers import get_translation_service
from src.api.schemas.translate_schema import (
    TranslateImageResponse,
    TranslateRequest,
    TranslateResponse,
)
from src.api.services.translation_service import TranslationService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Translation"])


def _error_response(status_code: int, message: str) -> JSONResponse:
    """Return a consistent JSON error body for the web client."""
    return JSONResponse(
        status_code=status_code,
        content=TranslateImageResponse(
            success=False,
            error=message,
        ).model_dump(),
    )


# ---------------------------------------------------------------------------
# POST /translate
# ---------------------------------------------------------------------------


@router.post(
    "/translate",
    response_model=TranslateResponse,
    status_code=status.HTTP_200_OK,
    summary="Translate Kaithi text to Hindi",
    description=(
        "Accepts raw Kaithi script text and returns the Hindi translation "
        "produced by the LLM pipeline."
    ),
)
async def translate_text(
    request: TranslateRequest,
    service: TranslationService = Depends(get_translation_service),
) -> TranslateResponse:
    """Translate a Kaithi text string to Hindi."""
    logger.info(
        "POST /translate — strategy='%s', input_chars=%d",
        request.strategy.value,
        len(request.kaithi_text),
    )

    try:
        hindi_text = service.translate(
            kaithi_text=request.kaithi_text,
            strategy=request.strategy,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
        )
    except ValueError as exc:
        logger.warning("POST /translate validation error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except RuntimeError as exc:
        logger.error("POST /translate pipeline error: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Translation pipeline failed. Please try again.",
        ) from exc

    return TranslateResponse(
        hindi_text=hindi_text,
        source_text=request.kaithi_text,
        strategy_used=request.strategy.value,
    )


# ---------------------------------------------------------------------------
# POST /translate-image
# ---------------------------------------------------------------------------


@router.post(
    "/translate-image",
    response_model=TranslateImageResponse,
    status_code=status.HTTP_200_OK,
    summary="OCR + translate a manuscript image to Hindi",
    description=(
        "Upload a Kaithi manuscript image as multipart form field ``image``. "
        "The API runs TrOCR to extract text, then Llama to produce Hindi."
    ),
    responses={
        422: {"model": TranslateImageResponse},
        500: {"model": TranslateImageResponse},
    },
)
async def translate_image(
    image: UploadFile = File(
        ...,
        description="Kaithi manuscript image (JPEG, PNG, TIFF, BMP, or WebP).",
    ),
    service: TranslationService = Depends(get_translation_service),
) -> TranslateImageResponse | JSONResponse:
    """Run OCR + translation on an uploaded Kaithi image."""
    logger.info("POST /translate-image — filename='%s'", image.filename)

    try:
        result = await service.translate_image(file=image)
    except ValueError as exc:
        logger.warning("POST /translate-image validation error: %s", exc)
        return _error_response(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    except RuntimeError as exc:
        logger.error("POST /translate-image pipeline error: %s", exc, exc_info=True)
        return _error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "OCR or translation pipeline failed. Please try again.",
        )

    return TranslateImageResponse(
        success=True,
        ocr_text=result.ocr_text,
        translated_text=result.translated_text,
    )
