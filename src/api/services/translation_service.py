"""Translation service — orchestrates the Kaithi-text-to-Hindi pipeline.

This service is the sole boundary between the API layer and the translation
domain modules (``KaithiTokenizer``, ``PromptManager``, ``LlamaTranslator``).
For image uploads it also coordinates with :class:`OCRService` to run the full
Image → OCR → Llama → Hindi flow.  Routes never import domain objects directly.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fastapi import UploadFile

from src.translation.config.loader import load_translation_configs
from src.translation.model.llama_translator import LlamaTranslator
from src.translation.prompts.prompt_manager import PromptManager, PromptStrategy
from src.translation.tokenizer.kaithi_tokenizer import KaithiTokenizer, TokenizerConfig

if TYPE_CHECKING:
    from src.api.services.ocr_service import OCRService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ImageTranslationResult:
    """Result of the image → OCR → translation pipeline."""

    ocr_text: str
    translated_text: str


class TranslationService:
    """Application-level service that wraps the Kaithi → Hindi pipeline.

    A single instance is created at startup and shared across requests via
    FastAPI dependency injection (see ``src/api/dependencies/providers.py``).

    The three domain components are injected via the constructor so they can
    be swapped or mocked in tests without touching this class.

    Args:
        tokenizer: A loaded :class:`~src.translation.tokenizer.kaithi_tokenizer.KaithiTokenizer`.
        prompt_manager: A :class:`~src.translation.prompts.prompt_manager.PromptManager`.
        translator: A loaded :class:`~src.translation.model.llama_translator.LlamaTranslator`.
        ocr_service: OCR service used by :meth:`translate_image`.
    """

    def __init__(
        self,
        tokenizer: KaithiTokenizer | None = None,
        prompt_manager: PromptManager | None = None,
        translator: LlamaTranslator | None = None,
        ocr_service: OCRService | None = None,
    ) -> None:
        self._tokenizer = tokenizer or self._build_default_tokenizer()
        self._prompt_manager = prompt_manager or PromptManager()
        self._translator = translator or self._build_default_translator()
        self._ocr = ocr_service
        logger.info("TranslationService initialised.")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def translate(
        self,
        kaithi_text: str,
        strategy: PromptStrategy = PromptStrategy.ZERO_SHOT,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> str:
        """Translate a Kaithi text string into Hindi.

        Pipeline executed::

            kaithi_text
              ↓  validate_input
            KaithiTokenizer (future — currently passes through)
              ↓  render prompt
            PromptManager
              ↓  apply runtime overrides
            LlamaTranslator.translate()
              ↓
            hindi_text

        Args:
            kaithi_text: Raw Kaithi script text.
            strategy: Prompt strategy to apply.
            max_tokens: Optional inference override for max new tokens.
            temperature: Optional inference override for sampling temperature.

        Returns:
            Hindi translation string.

        Raises:
            ValueError: If the input text is empty.
            RuntimeError: If any pipeline step raises an unexpected error.
        """
        kaithi_text = kaithi_text.strip()
        if not kaithi_text:
            raise ValueError("kaithi_text must not be empty.")

        logger.info(
            "translate() called (strategy='%s', input_chars=%d)",
            strategy.value,
            len(kaithi_text),
        )

        self._validate_text(kaithi_text)
        self._apply_overrides(max_tokens=max_tokens, temperature=temperature)
        hindi_text = self._run_translator(kaithi_text)

        logger.info("translate() complete (output_chars=%d)", len(hindi_text))
        return hindi_text

    async def translate_image(
        self,
        file: UploadFile,
        strategy: PromptStrategy = PromptStrategy.ZERO_SHOT,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> ImageTranslationResult:
        """Run the full image → OCR → Llama → Hindi pipeline.

        Pipeline::

            UploadFile
              ↓  OCRService.extract_text()
            Kaithi text
              ↓  LlamaTranslator.translate()
            Hindi text

        Args:
            file: Multipart image upload from the HTTP request.
            strategy: Prompt strategy forwarded to the text translation stage.
            max_tokens: Optional max-tokens override for the translator.
            temperature: Optional temperature override for the translator.

        Returns:
            :class:`ImageTranslationResult` with OCR and translation outputs.

        Raises:
            RuntimeError: If OCR service is not configured or a stage fails.
            ValueError: If validation fails or OCR returns empty text.
        """
        if self._ocr is None:
            raise RuntimeError(
                "OCR service is not configured. "
                "TranslationService requires an OCRService for translate_image()."
            )

        logger.info(
            "translate_image() called (filename='%s', strategy='%s')",
            file.filename,
            strategy.value,
        )

        try:
            kaithi_text = await self._ocr.extract_text(file)
        except (ValueError, RuntimeError):
            raise
        except Exception as exc:
            raise RuntimeError(f"OCR stage failed unexpectedly: {exc}") from exc

        if not kaithi_text.strip():
            raise ValueError(
                "OCR did not extract any text from the image. "
                "Try a clearer Kaithi manuscript image."
            )

        hindi_text = self.translate(
            kaithi_text,
            strategy=strategy,
            max_tokens=max_tokens,
            temperature=temperature,
        )

        logger.info(
            "translate_image() complete (ocr_chars=%d, translation_chars=%d)",
            len(kaithi_text),
            len(hindi_text),
        )
        return ImageTranslationResult(
            ocr_text=kaithi_text,
            translated_text=hindi_text,
        )

    @property
    def is_ready(self) -> bool:
        """``True`` when the Llama translator is loaded and ready."""
        return self._translator.is_ready

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _validate_text(self, text: str) -> None:
        """Delegate input validation to the tokenizer's validator.

        Args:
            text: Pre-stripped Kaithi input text.

        Raises:
            ValueError: If the tokenizer's ``validate_input`` rejects the text.
        """
        try:
            self._tokenizer.validate_input(text)
        except (TypeError, ValueError):
            raise
        except Exception as exc:
            raise RuntimeError(f"Tokenizer validation raised an unexpected error: {exc}") from exc

    def _apply_overrides(
        self,
        max_tokens: int | None,
        temperature: float | None,
    ) -> None:
        """Push per-request inference overrides into the translator config.

        Args:
            max_tokens: New value for ``max_new_tokens``, or ``None`` to keep current.
            temperature: New value for ``temperature``, or ``None`` to keep current.
        """
        overrides: dict = {}
        if max_tokens is not None:
            overrides["max_new_tokens"] = max_tokens
        if temperature is not None:
            overrides["temperature"] = temperature
        if overrides:
            self._translator.configure(**overrides)
            logger.debug("Inference overrides applied: %s", overrides)

    def _build_prompt(self, kaithi_text: str, strategy: PromptStrategy) -> str:
        """Render the translation prompt via the PromptManager.

        Args:
            kaithi_text: Validated Kaithi source text.
            strategy: Prompt strategy to use for rendering.

        Returns:
            Fully rendered prompt string.

        Raises:
            RuntimeError: If the PromptManager raises an unexpected error.
        """
        try:
            return self._prompt_manager.render(kaithi_text, strategy=strategy)
        except (ValueError, KeyError):
            raise
        except Exception as exc:
            raise RuntimeError(f"PromptManager raised an unexpected error: {exc}") from exc

    def _run_translator(self, kaithi_text: str) -> str:
        """Pass Kaithi OCR text to the LlamaTranslator.

        Args:
            kaithi_text: Validated Kaithi source text from OCR or user input.

        Returns:
            Hindi translation string.

        Raises:
            RuntimeError: If the translator raises an unexpected error.
        """
        try:
            return self._translator.translate(kaithi_text)
        except (ValueError, RuntimeError):
            raise
        except Exception as exc:
            raise RuntimeError(f"LlamaTranslator raised an unexpected error: {exc}") from exc

    # ------------------------------------------------------------------
    # Default component factories
    # ------------------------------------------------------------------

    @staticmethod
    def _build_default_tokenizer() -> KaithiTokenizer:
        """Create and load a default :class:`KaithiTokenizer`.

        Returns:
            A KaithiTokenizer instance (placeholder backend).
        """
        tokenizer = KaithiTokenizer(config=TokenizerConfig())
        tokenizer.load_tokenizer()
        return tokenizer

    @staticmethod
    def _build_default_translator() -> LlamaTranslator:
        """Create and load a default :class:`LlamaTranslator`.

        Returns:
            A LlamaTranslator instance ready for inference.
        """
        model_config, inference_config = load_translation_configs()
        translator = LlamaTranslator(
            model_config=model_config,
            inference_config=inference_config,
        )
        translator.load()
        return translator
