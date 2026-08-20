"""Production translation service — OCR + registry-backed inference."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from fastapi import UploadFile
from sqlalchemy.orm import Session

from backend.models.translation_history import TranslationHistory, TranslationInputType
from backend.services.inference_service import InferenceError, InferenceService
from backend.services.model_server import get_model_server
from backend.services.ocr_service import ProductionOCRService

logger = logging.getLogger(__name__)

MAX_KAITHI_TEXT_LENGTH = 8000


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


@dataclass(frozen=True)
class CombinedTranslationResult:
    input_type: TranslationInputType
    kaithi_text: str | None
    ocr_text: str | None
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

    async def translate_combined(
        self,
        db: Session,
        *,
        image: UploadFile | None = None,
        kaithi_text: str | None = None,
        user_id: str | None = None,
    ) -> CombinedTranslationResult:
        has_image = image is not None and image.filename
        provided_text = (kaithi_text or "").strip()

        if not has_image and not provided_text:
            raise ValueError("Please upload an image or enter Kaithi text.")

        if provided_text and len(provided_text) > MAX_KAITHI_TEXT_LENGTH:
            raise ValueError(f"Kaithi text exceeds {MAX_KAITHI_TEXT_LENGTH} characters.")

        ocr_text: str | None = None
        if has_image:
            ocr_text = await self._ocr.extract_text(image)
            if not ocr_text.strip() and not provided_text:
                raise ValueError("OCR did not extract any text from the image.")

        if has_image and provided_text:
            input_type = TranslationInputType.BOTH
            source_parts = [part for part in (ocr_text.strip() if ocr_text else "", provided_text) if part]
            source_text = "\n\n".join(source_parts)
        elif has_image:
            input_type = TranslationInputType.IMAGE
            source_text = (ocr_text or "").strip()
        else:
            input_type = TranslationInputType.TEXT
            source_text = provided_text

        if not source_text:
            raise ValueError("Please upload an image or enter Kaithi text.")

        result = self.translate_text(db, source_text, user_id=user_id)

        if user_id:
            self._save_history(
                db,
                user_id=user_id,
                input_type=input_type,
                kaithi_text=provided_text or None,
                ocr_text=ocr_text.strip() if ocr_text and ocr_text.strip() else None,
                hindi_text=result.hindi_text,
                model_version=result.model_version,
            )

        return CombinedTranslationResult(
            input_type=input_type,
            kaithi_text=provided_text or None,
            ocr_text=ocr_text.strip() if ocr_text and ocr_text.strip() else None,
            hindi_text=result.hindi_text,
            model_version=result.model_version,
        )

    @staticmethod
    def _save_history(
        db: Session,
        *,
        user_id: str,
        input_type: TranslationInputType,
        kaithi_text: str | None,
        ocr_text: str | None,
        hindi_text: str,
        model_version: str,
    ) -> None:
        entry = TranslationHistory(
            user_id=user_id,
            input_type=input_type,
            kaithi_text=kaithi_text,
            ocr_text=ocr_text,
            hindi_text=hindi_text,
            model_version=model_version,
        )
        db.add(entry)
        db.commit()
        logger.info(
            "translation history saved user=%s type=%s",
            user_id,
            input_type.value,
        )
