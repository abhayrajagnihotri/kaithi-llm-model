"""Production model server — in-memory Llama serving with registry integration."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModelVersionInfo:
    model_name: str
    version: str
    accuracy: Optional[float]
    path: str
    created_at: Optional[datetime]
    device: str
    loaded: bool


class ModelServer:
    """Thread-safe singleton that keeps the production translation model in memory."""

    _instance: Optional["ModelServer"] = None
    _lock = threading.Lock()

    def __init__(self) -> None:
        self._model_lock = threading.RLock()
        self._translator: Any = None
        self._version = "default"
        self._model_name = get_settings().model_name
        self._model_path = ""
        self._accuracy: Optional[float] = None
        self._created_at: Optional[datetime] = None
        self._device = "cpu"
        self._loaded = False
        self._simulation = get_settings().inference_simulation

    @classmethod
    def get_instance(cls) -> "ModelServer":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        with cls._lock:
            cls._instance = None

    def load_model(
        self,
        *,
        model_path: Optional[str] = None,
        model_name: Optional[str] = None,
        version: Optional[str] = None,
        accuracy: Optional[float] = None,
        created_at: Optional[datetime] = None,
    ) -> None:
        """Load or reload the translation model into memory."""
        with self._model_lock:
            settings = get_settings()
            self._model_name = model_name or settings.model_name
            self._version = version or settings.model_version
            self._model_path = model_path or ""
            self._accuracy = accuracy
            self._created_at = created_at

            if self._simulation:
                self._translator = _SimulationTranslator(self._model_name, self._version)
                self._device = "simulation"
                self._loaded = True
                logger.info(
                    "ModelServer loaded simulation model %s v%s",
                    self._model_name,
                    self._version,
                )
                return

            try:
                import torch
                from dataclasses import replace

                from src.translation.config.loader import load_translation_configs
                from src.translation.model.llama_translator import LlamaTranslator

                self._device = "cuda" if torch.cuda.is_available() else "cpu"
                model_config, inference_config = load_translation_configs()

                if model_path and Path(model_path).exists():
                    model_config = replace(model_config, model_name_or_path=model_path)

                translator = LlamaTranslator(
                    model_config=model_config,
                    inference_config=inference_config,
                )
                translator.load()
                self._translator = translator
                self._loaded = True
                logger.info(
                    "ModelServer loaded %s v%s on %s from %s",
                    self._model_name,
                    self._version,
                    self._device,
                    model_path or "default-config",
                )
            except Exception as exc:
                logger.warning("Falling back to simulation model (%s)", exc)
                self._simulation = True
                self._translator = _SimulationTranslator(self._model_name, self._version)
                self._device = "simulation"
                self._loaded = True

    def predict(self, kaithi_text: str, **kwargs: Any) -> str:
        """Translate Kaithi text to Hindi using the loaded model."""
        text = kaithi_text.strip()
        if not text:
            raise ValueError("Input text must not be empty.")

        with self._model_lock:
            if not self._loaded or self._translator is None:
                self.load_model()
            assert self._translator is not None
            return self._translator.translate(text, **kwargs)

    def reload_model(
        self,
        *,
        model_path: Optional[str] = None,
        model_name: Optional[str] = None,
        version: Optional[str] = None,
        accuracy: Optional[float] = None,
        created_at: Optional[datetime] = None,
    ) -> bool:
        """Hot-reload production model weights."""
        try:
            self.load_model(
                model_path=model_path,
                model_name=model_name,
                version=version,
                accuracy=accuracy,
                created_at=created_at,
            )
            return True
        except Exception as exc:
            logger.exception("Model reload failed: %s", exc)
            return False

    def get_version_info(self) -> ModelVersionInfo:
        return ModelVersionInfo(
            model_name=self._model_name,
            version=self._version,
            accuracy=self._accuracy,
            path=self._model_path,
            created_at=self._created_at,
            device=self._device,
            loaded=self._loaded,
        )

    @property
    def is_ready(self) -> bool:
        return self._loaded


class _SimulationTranslator:
    """Deterministic translator for dev/test without GPU."""

    def __init__(self, model_name: str, version: str) -> None:
        self._model_name = model_name
        self._version = version

    def translate(self, text: str, **kwargs: Any) -> str:
        return f"[{self._model_name}:{self._version}] {text}"


def get_model_server() -> ModelServer:
    return ModelServer.get_instance()


def reset_model_server() -> None:
    ModelServer.reset_instance()
