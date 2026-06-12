"""Combined OCR + Translation pipeline service.

Composes :class:`OCRService` and :class:`TranslationService` into a single
end-to-end call:  image → Kaithi text → Hindi text.

The two underlying services remain independent; this class is the only place
that wires them together, keeping each service individually testable.
"""

import logging
from dataclasses import dataclass

from fastapi import UploadFile

from src.api.services.ocr_service import OCRService
from src.api.services.translation_service import TranslationService
from src.translation.prompts.prompt_manager import PromptStrategy

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PipelineResult:
    """Immutable result of the combined OCR + Translation pipeline.

    Attributes:
        extracted_kaithi_text: Kaithi text produced by the OCR stage.
        translated_hindi_text: Hindi text produced by the translation stage.
    """

    extracted_kaithi_text: str
    translated_hindi_text: str


class PipelineService:
    """End-to-end service: image → OCR → translation → Hindi text.

    A single instance is created at startup and shared via FastAPI dependency
    injection.  It delegates all domain work to the two underlying services and
    adds only the cross-cutting coordination logic.

    Args:
        ocr_service: An initialised :class:`OCRService`.
        translation_service: An initialised :class:`TranslationService`.
    """

    def __init__(
        self,
        ocr_service: OCRService,
        translation_service: TranslationService,
    ) -> None:
        self._ocr = ocr_service
        self._translation = translation_service
        logger.info("PipelineService initialised.")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def run(
        self,
        file: UploadFile,
        strategy: PromptStrategy = PromptStrategy.ZERO_SHOT,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> PipelineResult:
        """Execute the full image → Kaithi → Hindi pipeline.

        Args:
            file: Multipart image upload from the HTTP request.
            strategy: Prompt strategy forwarded to the translation stage.
            max_tokens: Optional max-tokens override for the translator.
            temperature: Optional temperature override for the translator.

        Returns:
            A :class:`PipelineResult` carrying both intermediate and final outputs.

        Raises:
            ValueError: Propagated from OCR or translation validation.
            RuntimeError: Propagated from either service on unexpected failures.
        """
        logger.info(
            "PipelineService.run() called (filename='%s', strategy='%s')",
            file.filename,
            strategy.value,
        )

        kaithi_text = await self._run_ocr(file)
        hindi_text = self._run_translation(
            kaithi_text,
            strategy=strategy,
            max_tokens=max_tokens,
            temperature=temperature,
        )

        result = PipelineResult(
            extracted_kaithi_text=kaithi_text,
            translated_hindi_text=hindi_text,
        )

        logger.info(
            "PipelineService.run() complete "
            "(ocr_chars=%d, translation_chars=%d)",
            len(kaithi_text),
            len(hindi_text),
        )
        return result

    @property
    def is_ready(self) -> bool:
        """``True`` when both underlying services are healthy."""
        return self._ocr.is_ready and self._translation.is_ready

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    async def _run_ocr(self, file: UploadFile) -> str:
        """Run the OCR stage and return Kaithi text.

        Args:
            file: Validated multipart upload.

        Returns:
            Kaithi text extracted from the image.

        Raises:
            ValueError: If the upload is invalid.
            RuntimeError: If the OCR predictor fails.
        """
        try:
            return await self._ocr.extract_text(file)
        except (ValueError, RuntimeError):
            raise
        except Exception as exc:
            raise RuntimeError(f"OCR stage failed unexpectedly: {exc}") from exc

    def _run_translation(
        self,
        kaithi_text: str,
        strategy: PromptStrategy,
        max_tokens: int | None,
        temperature: float | None,
    ) -> str:
        """Run the translation stage and return Hindi text.

        Args:
            kaithi_text: Kaithi text from the OCR stage.
            strategy: Prompt strategy.
            max_tokens: Optional max-tokens override.
            temperature: Optional temperature override.

        Returns:
            Hindi translation string.

        Raises:
            ValueError: If the text is empty or invalid.
            RuntimeError: If the translator fails.
        """
        try:
            return self._translation.translate(
                kaithi_text,
                strategy=strategy,
                max_tokens=max_tokens,
                temperature=temperature,
            )
        except (ValueError, RuntimeError):
            raise
        except Exception as exc:
            raise RuntimeError(f"Translation stage failed unexpectedly: {exc}") from exc
