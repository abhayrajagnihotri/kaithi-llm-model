"""Llama-based Kaithi-to-Hindi translation wrapper.

This module defines :class:`LlamaTranslator`, a production-ready interface
around Hugging Face causal-LM checkpoints (TinyLlama today; Llama 3.x and
fine-tuned Kaithi models later).  All model-specific logic is isolated here
so the rest of the codebase depends only on the stable public API:
``load()``, ``translate()``, and ``configure()``.

Architecture::

    LlamaTranslator
          |
          v
    HuggingFace AutoModelForCausalLM + AutoTokenizer
          |
          v
    Future extensions:
      - LoRA adapter (PeftModel)
      - 4-bit / 8-bit quantisation (bitsandbytes)
      - Fine-tuned Kaithi checkpoint swap
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from backend.utils.huggingface_auth import hf_pretrained_kwargs

logger = logging.getLogger(__name__)

DEFAULT_MODEL_NAME: str = "TinyLlama/TinyLlama-1.1B-Chat-v1.0"


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


@dataclass
class InferenceConfig:
    """Holds all inference hyper-parameters in one place.

    All fields carry sensible defaults so callers can override only what they
    need via :meth:`LlamaTranslator.configure`.

    Attributes:
        max_new_tokens: Maximum number of tokens the model may generate.
        temperature: Sampling temperature.  Lower → more deterministic.
        top_p: Nucleus-sampling probability mass.
        top_k: Top-k sampling cutoff (0 = disabled).
        repetition_penalty: Penalty applied to already-seen tokens.
        do_sample: Whether to use sampling; ``False`` uses greedy decoding.
        device: Target device string — ``cpu``, ``cuda``, ``mps``, or ``auto``.
    """

    max_new_tokens: int = 256
    temperature: float = 0.7
    top_p: float = 0.9
    top_k: int = 50
    repetition_penalty: float = 1.1
    do_sample: bool = True
    device: str = "auto"
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class ModelConfig:
    """Paths and identifiers needed to locate model artefacts.

    Attributes:
        model_name_or_path: HuggingFace model ID or local directory path.
        adapter_path: Optional path to a LoRA adapter checkpoint directory.
        tokenizer_name_or_path: Tokenizer source; defaults to
            *model_name_or_path* when ``None``.
        load_in_8bit: Enable 8-bit quantisation (bitsandbytes).
        load_in_4bit: Enable 4-bit quantisation (bitsandbytes).
    """

    model_name_or_path: str = ""
    adapter_path: str | None = None
    tokenizer_name_or_path: str | None = None
    load_in_8bit: bool = False
    load_in_4bit: bool = False

    def resolved_model_name(self) -> str:
        """Return the effective model identifier, falling back to the default."""
        return (
            self.model_name_or_path.strip()
            or os.getenv("TRANSLATION_MODEL_NAME_OR_PATH", "").strip()
            or DEFAULT_MODEL_NAME
        )


# ---------------------------------------------------------------------------
# Translator
# ---------------------------------------------------------------------------


class LlamaTranslator:
    """Production-ready wrapper for Llama-based Kaithi → Hindi translation.

    Usage::

        from src.translation.config.loader import load_translation_configs

        model_cfg, infer_cfg = load_translation_configs()
        translator = LlamaTranslator(
            model_config=model_cfg,
            inference_config=infer_cfg,
        )
        translator.load()
        hindi_text = translator.translate("𑂍𑂶𑂟𑂲 𑂧𑂶𑂩𑂅𑂶")

    The class is intentionally stateful so that the expensive model-load
    happens once and ``translate()`` can be called repeatedly.
    """

    _PROMPT_TEMPLATE: str = (
        "Translate the following Kaithi text into Hindi:\n\n{text}\n\nHindi:"
    )

    def __init__(
        self,
        model_config: ModelConfig | None = None,
        inference_config: InferenceConfig | None = None,
    ) -> None:
        """Initialise configs and internal state without loading weights.

        Args:
            model_config: Model/tokenizer paths and quantisation settings.
            inference_config: Generation hyper-parameters.
        """
        self.model_config = model_config or ModelConfig()
        self.inference_config = inference_config or InferenceConfig()

        self._model: AutoModelForCausalLM | None = None
        self._tokenizer: AutoTokenizer | None = None
        self._device: torch.device = torch.device("cpu")
        self._adapter_loaded: bool = False
        self._is_ready: bool = False

        logger.debug(
            "LlamaTranslator created (model_path='%s', device='%s')",
            self.model_config.resolved_model_name(),
            self.inference_config.device,
        )

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def load(self) -> None:
        """Load tokenizer, model weights, and optional LoRA adapter.

        Idempotent — subsequent calls are no-ops once the model is ready.

        Raises:
            RuntimeError: If model loading fails for any reason.
        """
        if self._is_ready:
            logger.debug("load() called but model already ready — skipping.")
            return

        model_name = self.model_config.resolved_model_name()
        logger.info("Loading LlamaTranslator (model='%s')", model_name)

        try:
            self._device = self._resolve_device(self.inference_config.device)
            self.inference_config.device = str(self._device)
            self._load_tokenizer()
            self._load_model()
            if self.model_config.adapter_path:
                self.load_adapter(self.model_config.adapter_path)
            self._model.eval()
            self._is_ready = True
        except Exception as exc:
            self._is_ready = False
            self._model = None
            self._tokenizer = None
            raise RuntimeError(f"LlamaTranslator failed to load: {exc}") from exc

        logger.info(
            "LlamaTranslator ready (model='%s', device='%s')",
            model_name,
            self._device,
        )

    def _load_tokenizer(self) -> None:
        """Initialise the tokenizer from disk or HuggingFace Hub."""
        tokenizer_source = (
            self.model_config.tokenizer_name_or_path
            or self.model_config.resolved_model_name()
        )
        logger.debug("Loading tokenizer from '%s'", tokenizer_source)

        try:
            self._tokenizer = AutoTokenizer.from_pretrained(
                tokenizer_source,
                **hf_pretrained_kwargs(),
            )
        except Exception as exc:
            raise RuntimeError(
                f"Failed to load tokenizer from '{tokenizer_source}': {exc}"
            ) from exc

        if self._tokenizer.pad_token is None:
            self._tokenizer.pad_token = self._tokenizer.eos_token

    def _load_model(self) -> None:
        """Load Llama model weights with optional quantisation."""
        model_name = self.model_config.resolved_model_name()
        logger.debug(
            "Loading model weights from '%s' (8bit=%s, 4bit=%s)",
            model_name,
            self.model_config.load_in_8bit,
            self.model_config.load_in_4bit,
        )

        load_kwargs: dict[str, Any] = {}

        if self.model_config.load_in_4bit or self.model_config.load_in_8bit:
            try:
                from transformers import BitsAndBytesConfig
            except ImportError as exc:
                raise RuntimeError(
                    "Quantisation requested but transformers BitsAndBytesConfig "
                    "is unavailable. Install bitsandbytes for 4-bit/8-bit loading."
                ) from exc

            if self.model_config.load_in_4bit:
                load_kwargs["quantization_config"] = BitsAndBytesConfig(
                    load_in_4bit=True,
                )
            else:
                load_kwargs["quantization_config"] = BitsAndBytesConfig(
                    load_in_8bit=True,
                )
            load_kwargs["device_map"] = "auto"
        else:
            dtype = self._select_dtype(self._device)
            load_kwargs["torch_dtype"] = dtype

        try:
            self._model = AutoModelForCausalLM.from_pretrained(
                model_name,
                **load_kwargs,
                **hf_pretrained_kwargs(),
            )
        except Exception as exc:
            raise RuntimeError(
                f"Failed to load model from '{model_name}': {exc}"
            ) from exc

        if not (self.model_config.load_in_4bit or self.model_config.load_in_8bit):
            try:
                self._model.to(self._device)
            except Exception as exc:
                logger.warning(
                    "Failed to move model to %s (%s); falling back to CPU.",
                    self._device,
                    exc,
                )
                self._device = torch.device("cpu")
                self.inference_config.device = "cpu"
                self._model.to(self._device)

    def load_adapter(self, adapter_path: str | Path) -> None:
        """Merge a LoRA adapter checkpoint into the loaded base model.

        Args:
            adapter_path: Directory containing LoRA adapter files.

        Raises:
            RuntimeError: If the base model has not been loaded yet, or if
                adapter loading fails.
        """
        path = Path(adapter_path)
        if self._model is None:
            raise RuntimeError(
                "Base model must be loaded before attaching a LoRA adapter. "
                "Call load() first."
            )

        logger.info("Loading LoRA adapter from '%s'", path)
        try:
            from peft import PeftModel

            self._model = PeftModel.from_pretrained(self._model, str(path))
            self._adapter_loaded = True
        except Exception as exc:
            raise RuntimeError(
                f"Failed to load LoRA adapter from '{path}': {exc}"
            ) from exc

        logger.info("LoRA adapter loaded from '%s'", path)

    # ------------------------------------------------------------------
    # Inference
    # ------------------------------------------------------------------

    def translate(self, text: str) -> str:
        """Translate Kaithi OCR text into Hindi.

        Args:
            text: Source text in Kaithi script (typically OCR output).

        Returns:
            Clean Hindi translation string.

        Raises:
            RuntimeError: If the model has not been loaded via :meth:`load`.
            ValueError: If *text* is empty or whitespace-only.
        """
        self._assert_ready()

        if text is None or not isinstance(text, str):
            raise ValueError("Input text must be a non-empty string.")

        text = text.strip()
        if not text:
            raise ValueError("Input text must not be empty.")

        logger.info("Translating input (%d chars)", len(text))
        prompt = self._build_prompt(text)
        result = self._generate(prompt)
        logger.info("Translation complete (%d chars)", len(result))
        return result

    def _build_prompt(self, text: str) -> str:
        """Format the translation prompt sent to the model.

        Uses the project-standard template and, for chat-tuned checkpoints,
        wraps it with ``apply_chat_template`` when available.
        """
        user_content = self._PROMPT_TEMPLATE.format(text=text)

        if self._tokenizer is not None and getattr(self._tokenizer, "chat_template", None):
            messages = [{"role": "user", "content": user_content}]
            return self._tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
            )

        return user_content

    def _generate(self, prompt: str) -> str:
        """Run model inference and decode only the newly generated tokens."""
        assert self._model is not None
        assert self._tokenizer is not None

        logger.debug("_generate() called (prompt length=%d chars)", len(prompt))

        try:
            inputs = self._tokenizer(
                prompt,
                return_tensors="pt",
                truncation=True,
            )
        except Exception as exc:
            raise RuntimeError(f"Tokenization failed: {exc}") from exc

        input_ids = inputs["input_ids"].to(self._device)
        attention_mask = inputs.get("attention_mask")
        if attention_mask is not None:
            attention_mask = attention_mask.to(self._device)

        input_length = input_ids.shape[-1]
        gen_kwargs = self._build_generation_kwargs()

        try:
            with torch.no_grad():
                output_ids = self._model.generate(
                    input_ids,
                    attention_mask=attention_mask,
                    **gen_kwargs,
                )
        except Exception as exc:
            raise RuntimeError(f"model.generate() failed: {exc}") from exc

        new_token_ids = output_ids[0][input_length:]
        decoded = self._tokenizer.decode(
            new_token_ids,
            skip_special_tokens=True,
        )
        return self._clean_decoded_output(decoded)

    def _build_generation_kwargs(self) -> dict[str, Any]:
        """Build safe ``generate`` kwargs from :attr:`inference_config`."""
        assert self._tokenizer is not None

        kwargs: dict[str, Any] = {
            "max_new_tokens": max(1, self.inference_config.max_new_tokens),
            "pad_token_id": self._tokenizer.pad_token_id,
            "eos_token_id": self._tokenizer.eos_token_id,
            "repetition_penalty": self.inference_config.repetition_penalty,
        }

        if self.inference_config.do_sample:
            kwargs.update(
                do_sample=True,
                temperature=max(0.01, self.inference_config.temperature),
                top_p=min(max(self.inference_config.top_p, 0.0), 1.0),
                top_k=max(0, self.inference_config.top_k),
            )
        else:
            kwargs["do_sample"] = False

        kwargs.update(self.inference_config.extra)
        return kwargs

    @staticmethod
    def _clean_decoded_output(text: str) -> str:
        """Strip whitespace and common chat-model artefacts from output."""
        cleaned = text.strip()
        for marker in ("<|assistant|>", "</s>", "<s>"):
            cleaned = cleaned.replace(marker, "")
        return cleaned.strip()

    @staticmethod
    def _resolve_device(requested: str) -> torch.device:
        """Resolve the inference device with graceful CPU fallback."""
        normalized = (requested or "auto").strip().lower()

        if normalized == "auto":
            if torch.cuda.is_available():
                return torch.device("cuda")
            if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                return torch.device("mps")
            return torch.device("cpu")

        if normalized == "cuda":
            if torch.cuda.is_available():
                return torch.device("cuda")
            logger.warning("CUDA requested but unavailable; using CPU.")
            return torch.device("cpu")

        if normalized == "mps":
            if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                return torch.device("mps")
            logger.warning("MPS requested but unavailable; using CPU.")
            return torch.device("cpu")

        if normalized == "cpu":
            return torch.device("cpu")

        logger.warning("Unknown device '%s'; defaulting to CPU.", requested)
        return torch.device("cpu")

    @staticmethod
    def _select_dtype(device: torch.device) -> torch.dtype:
        """Pick a reasonable floating-point dtype for the target device."""
        if device.type in {"cuda", "mps"}:
            return torch.float16
        return torch.float32

    # ------------------------------------------------------------------
    # Configuration management
    # ------------------------------------------------------------------

    def configure(self, **kwargs: Any) -> None:
        """Update inference hyper-parameters at runtime without reloading."""
        known_fields = InferenceConfig.__dataclass_fields__
        for key, value in kwargs.items():
            if key in known_fields:
                setattr(self.inference_config, key, value)
                logger.debug("InferenceConfig.%s = %r", key, value)
            else:
                self.inference_config.extra[key] = value
                logger.warning(
                    "Unknown inference config key '%s' stored in extra dict.", key
                )

    def get_config(self) -> dict[str, Any]:
        """Return a snapshot of the current inference configuration."""
        return {
            k: getattr(self.inference_config, k)
            for k in InferenceConfig.__dataclass_fields__
        }

    # ------------------------------------------------------------------
    # Status helpers
    # ------------------------------------------------------------------

    @property
    def is_ready(self) -> bool:
        """``True`` if the model has been loaded and is ready for inference."""
        return self._is_ready

    @property
    def adapter_loaded(self) -> bool:
        """``True`` if a LoRA adapter is currently attached to the model."""
        return self._adapter_loaded

    @property
    def device(self) -> torch.device:
        """The torch device used for inference."""
        return self._device

    def _assert_ready(self) -> None:
        if not self._is_ready:
            raise RuntimeError(
                "LlamaTranslator is not ready. Call load() before translate()."
            )

    def __repr__(self) -> str:
        return (
            f"LlamaTranslator("
            f"model='{self.model_config.resolved_model_name()}', "
            f"adapter='{self.model_config.adapter_path}', "
            f"ready={self._is_ready}, "
            f"device='{self._device}')"
        )
