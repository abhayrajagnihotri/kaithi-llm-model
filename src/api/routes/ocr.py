"""POST /ocr — image upload → Kaithi text extraction."""

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from src.api.dependencies.providers import get_ocr_service
from src.api.schemas.ocr_schema import OCRResponse
from src.api.services.ocr_service import OCRService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ocr", tags=["OCR"])


@router.post(
    "",
    response_model=OCRResponse,
    status_code=status.HTTP_200_OK,
    summary="Extract Kaithi text from a manuscript image",
    description=(
        "Upload a scanned manuscript image (JPEG, PNG, TIFF, BMP, or WebP). "
        "The OCR pipeline preprocesses the image and returns the extracted "
        "Kaithi script text."
    ),
)
async def run_ocr(
    file: UploadFile = File(
        ...,
        description="Scanned manuscript image. Supported formats: JPEG, PNG, TIFF, BMP, WebP.",
    ),
    service: OCRService = Depends(get_ocr_service),
) -> OCRResponse:
    """Run the OCR pipeline on an uploaded manuscript image.

    Args:
        file: Multipart image upload.
        service: Injected OCR service singleton.

    Returns:
        :class:`~src.api.schemas.ocr_schema.OCRResponse` with extracted text.

    Raises:
        422: If validation of the uploaded file fails.
        500: If the OCR pipeline raises an unexpected error.
    """
    logger.info("POST /ocr — filename='%s'", file.filename)

    try:
        extracted_text = await service.extract_text(file)
    except ValueError as exc:
        logger.warning("POST /ocr validation error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except RuntimeError as exc:
        logger.error("POST /ocr pipeline error: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="OCR pipeline failed. Please try again.",
        ) from exc

    return OCRResponse(
        extracted_text=extracted_text,
        char_count=len(extracted_text),
    )
