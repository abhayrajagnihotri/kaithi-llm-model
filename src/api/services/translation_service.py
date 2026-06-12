"""Translation service — orchestrates the Kaithi-text-to-Hindi pipeline.

This service is the sole boundary between the API layer and the translation
domain modules (``KaithiTokenizer``, ``PromptManager``, ``LlamaTranslator``).
Routes never import domain objects directly.
"""

import logging

from src.translation.model.llama_translator import InferenceConfig, LlamaTranslator, ModelConfig
from src.translation.prompts.prompt_manager import PromptManager, PromptStrategy
from src.translation.tokenizer.kaithi_tokenizer import KaithiTokenizer, TokenizerConfig

logger = logging.getLogger(__name__)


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
    """

    def __init__(
        self,
        tokenizer: KaithiTokenizer | None = None,
        prompt_manager: PromptManager | None = None,
        translator: LlamaTranslator | None = None,
    ) -> None:
        self._tokenizer = tokenizer or self._build_default_tokenizer()
        self._prompt_manager = prompt_manager or PromptManager()
        self._translator = translator or self._build_default_translator()
        self._ready: bool = True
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
        prompt = self._build_prompt(kaithi_text, strategy)
        hindi_text = self._run_translator(prompt)

        logger.info("translate() complete (output_chars=%d)", len(hindi_text))
        return hindi_text

    @property
    def is_ready(self) -> bool:
        """``True`` when the service is initialised and healthy."""
        return self._ready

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

    def _run_translator(self, prompt: str) -> str:
        """Pass the rendered prompt to the LlamaTranslator.

        Args:
            prompt: Fully rendered prompt string.

        Returns:
            Hindi translation string.

        Raises:
            RuntimeError: If the translator raises an unexpected error.
        """
        try:
            return self._translator.translate(prompt)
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
        translator = LlamaTranslator(
            model_config=ModelConfig(),
            inference_config=InferenceConfig(),
        )
        translator.load()
        return translator
