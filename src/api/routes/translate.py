"""POST /translate and POST /translate-image route definitions."""

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from src.api.dependencies.providers import get_pipeline_service, get_translation_service
from src.api.schemas.translate_schema import (
    TranslateImageResponse,
    TranslateRequest,
    TranslateResponse,
)
from src.api.services.pipeline_service import PipelineService
from src.api.services.translation_service import TranslationService
from src.translation.prompts.prompt_manager import PromptStrategy

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Translation"])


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
        "produced by the LLM pipeline.  An optional ``strategy`` field "
        "controls the prompt template used (``zero_shot``, ``instruction``, "
        "``few_shot``, ``fine_tuned``)."
    ),
)
async def translate_text(
    request: TranslateRequest,
    service: TranslationService = Depends(get_translation_service),
) -> TranslateResponse:
    """Translate a Kaithi text string to Hindi.

    Args:
        request: JSON request body with ``kaithi_text`` and optional overrides.
        service: Injected translation service singleton.

    Returns:
        :class:`~src.api.schemas.translate_schema.TranslateResponse`.

    Raises:
        422: If the request body fails validation.
        500: If the translation pipeline raises an unexpected error.
    """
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
        "Upload a scanned Kaithi manuscript image. The API runs the OCR "
        "pipeline to extract Kaithi text and then translates it to Hindi. "
        "Both intermediate (Kaithi) and final (Hindi) outputs are returned."
    ),
)
async def translate_image(
    file: UploadFile = File(
        ...,
        description="Scanned manuscript image. Supported formats: JPEG, PNG, TIFF, BMP, WebP.",
    ),
    strategy: PromptStrategy = PromptStrategy.ZERO_SHOT,
    max_tokens: int | None = None,
    temperature: float | None = None,
    service: PipelineService = Depends(get_pipeline_service),
) -> TranslateImageResponse:
    """Run the combined OCR + translation pipeline on an uploaded image.

    Args:
        file: Multipart image upload.
        strategy: Prompt strategy forwarded to the translation stage.
        max_tokens: Optional max-tokens override for the translator.
        temperature: Optional temperature override for the translator.
        service: Injected pipeline service singleton.

    Returns:
        :class:`~src.api.schemas.translate_schema.TranslateImageResponse`
        with both OCR output and Hindi translation.

    Raises:
        422: If the image upload or text validation fails.
        500: If the OCR or translation pipeline raises an unexpected error.
    """
    logger.info(
        "POST /translate-image — filename='%s', strategy='%s'",
        file.filename,
        strategy.value,
    )

    try:
        result = await service.run(
            file=file,
            strategy=strategy,
            max_tokens=max_tokens,
            temperature=temperature,
        )
    except ValueError as exc:
        logger.warning("POST /translate-image validation error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except RuntimeError as exc:
        logger.error("POST /translate-image pipeline error: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="OCR or translation pipeline failed. Please try again.",
        ) from exc

    return TranslateImageResponse(
        extracted_kaithi_text=result.extracted_kaithi_text,
        translated_hindi_text=result.translated_hindi_text,
        char_count_ocr=len(result.extracted_kaithi_text),
    )
