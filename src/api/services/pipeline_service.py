"""Combined OCR + Translation pipeline service.

Thin facade over :class:`TranslationService.translate_image` so existing
callers (health checks, tests) keep a stable entry point without duplicating
OCR + Llama orchestration logic.
"""

from __future__ import annotations

import logging

from fastapi import UploadFile

from src.api.services.ocr_service import OCRService
from src.api.services.translation_service import ImageTranslationResult, TranslationService
from src.translation.prompts.prompt_manager import PromptStrategy

logger = logging.getLogger(__name__)


class PipelineResult:
    """Immutable result of the combined OCR + Translation pipeline.

    Attributes:
        extracted_kaithi_text: Kaithi text produced by the OCR stage.
        translated_hindi_text: Hindi text produced by the translation stage.
    """

    __slots__ = ("extracted_kaithi_text", "translated_hindi_text")

    def __init__(self, extracted_kaithi_text: str, translated_hindi_text: str) -> None:
        self.extracted_kaithi_text = extracted_kaithi_text
        self.translated_hindi_text = translated_hindi_text

    @classmethod
    def from_image_result(cls, result: ImageTranslationResult) -> PipelineResult:
        return cls(
            extracted_kaithi_text=result.ocr_text,
            translated_hindi_text=result.translated_text,
        )


class PipelineService:
    """End-to-end service: image → OCR → translation → Hindi text."""

    def __init__(
        self,
        ocr_service: OCRService,
        translation_service: TranslationService,
    ) -> None:
        self._ocr = ocr_service
        self._translation = translation_service
        logger.info("PipelineService initialised.")

    async def run(
        self,
        file: UploadFile,
        strategy: PromptStrategy = PromptStrategy.ZERO_SHOT,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> PipelineResult:
        """Execute the full image → Kaithi → Hindi pipeline via TranslationService."""
        result = await self._translation.translate_image(
            file=file,
            strategy=strategy,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return PipelineResult.from_image_result(result)

    @property
    def is_ready(self) -> bool:
        """``True`` when both underlying services are healthy."""
        return self._ocr.is_ready and self._translation.is_ready
