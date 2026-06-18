"""Production translation service — OCR + registry-backed inference."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from fastapi import UploadFile
from sqlalchemy.orm import Session

from backend.services.inference_service import InferenceError, InferenceService
from backend.services.model_server import get_model_server
from backend.services.ocr_service import ProductionOCRService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TranslationResult:
    kaithi_text: str
    hindi_text: str
    model_version: str


@dataclass(frozen=True)
class ImageTranslationResult:
    ocr_text: str
    hindi_text: str
    model_version: str


class ProductionTranslationService:
    """Production translation using deployed model registry + OCR."""

    def __init__(
        self,
        ocr_service: ProductionOCRService | None = None,
        inference_service: InferenceService | None = None,
    ) -> None:
        self._ocr = ocr_service or ProductionOCRService()
        self._inference = inference_service or InferenceService()
        self._server = get_model_server()

    def warm_up(self) -> None:
        self._ocr.load()

    def translate_text(self, db: Session, kaithi_text: str, *, user_id: str | None = None) -> TranslationResult:
        result = self._inference.translate(db, kaithi_text, user_id=user_id)
        return TranslationResult(
            kaithi_text=result.input_text,
            hindi_text=result.translation,
            model_version=result.model_version,
        )

    async def translate_image(
        self,
        db: Session,
        file: UploadFile,
        *,
        user_id: str | None = None,
    ) -> ImageTranslationResult:
        kaithi_text = await self._ocr.extract_text(file)
        if not kaithi_text.strip():
            raise ValueError("OCR did not extract any text from the image.")
        result = self.translate_text(db, kaithi_text, user_id=user_id)
        return ImageTranslationResult(
            ocr_text=result.kaithi_text,
            hindi_text=result.hindi_text,
            model_version=result.model_version,
        )
