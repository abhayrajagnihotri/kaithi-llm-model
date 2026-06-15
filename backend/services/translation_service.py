"""Production translation service — OCR + model server."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from fastapi import UploadFile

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
    """Production translation using in-memory model server + OCR."""

    def __init__(
        self,
        ocr_service: ProductionOCRService | None = None,
    ) -> None:
        self._ocr = ocr_service or ProductionOCRService()
        self._server = get_model_server()

    def warm_up(self) -> None:
        self._ocr.load()
        if not self._server.is_ready:
            self._server.load_model()

    def translate_text(self, kaithi_text: str) -> TranslationResult:
        hindi = self._server.predict(kaithi_text)
        info = self._server.get_version_info()
        logger.info(
            "prediction text_in=%d text_out=%d model=%s",
            len(kaithi_text),
            len(hindi),
            info.version,
        )
        return TranslationResult(
            kaithi_text=kaithi_text.strip(),
            hindi_text=hindi,
            model_version=info.version,
        )

    async def translate_image(self, file: UploadFile) -> ImageTranslationResult:
        kaithi_text = await self._ocr.extract_text(file)
        if not kaithi_text.strip():
            raise ValueError("OCR did not extract any text from the image.")
        result = self.translate_text(kaithi_text)
        return ImageTranslationResult(
            ocr_text=result.kaithi_text,
            hindi_text=result.hindi_text,
            model_version=result.model_version,
        )
