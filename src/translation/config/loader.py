"""Load translation model and inference settings from YAML and environment variables.

Environment variables override values from ``model_config.yaml``.  This mirrors
the pattern used elsewhere in the project: YAML provides defaults; env vars
win in production deployments.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import yaml

from src.translation.model.llama_translator import (
    DEFAULT_MODEL_NAME,
    InferenceConfig,
    ModelConfig,
)

logger = logging.getLogger(__name__)

_CONFIG_PATH = Path(__file__).parent / "model_config.yaml"


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    return int(raw)


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    return float(raw)


def _env_str(name: str, default: str) -> str:
    return os.getenv(name, default).strip()


def _load_yaml(path: Path = _CONFIG_PATH) -> dict[str, Any]:
    if not path.is_file():
        logger.warning("Config file '%s' not found — using built-in defaults.", path)
        return {}
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    logger.debug("Loaded translation config from '%s'", path)
    return data


def load_translation_configs(
    config_path: Path | None = None,
) -> tuple[ModelConfig, InferenceConfig]:
    """Build :class:`ModelConfig` and :class:`InferenceConfig` from YAML + env.

    Supported environment variables (all optional):

    * ``TRANSLATION_MODEL_NAME_OR_PATH``
    * ``TRANSLATION_ADAPTER_PATH``
    * ``TRANSLATION_TOKENIZER_NAME_OR_PATH``
    * ``TRANSLATION_LOAD_IN_8BIT`` / ``TRANSLATION_LOAD_IN_4BIT``
    * ``TRANSLATION_MAX_NEW_TOKENS``, ``TRANSLATION_TEMPERATURE``,
      ``TRANSLATION_TOP_P``, ``TRANSLATION_TOP_K``,
      ``TRANSLATION_REPETITION_PENALTY``, ``TRANSLATION_DO_SAMPLE``
    * ``TRANSLATION_DEVICE`` — ``cpu`` | ``cuda`` | ``mps`` | ``auto``

    Args:
        config_path: Optional override for the YAML file location.

    Returns:
        A ``(ModelConfig, InferenceConfig)`` tuple ready for :class:`LlamaTranslator`.
    """
    yaml_cfg = _load_yaml(config_path or _CONFIG_PATH)
    model_yaml = yaml_cfg.get("model", {})
    inference_yaml = yaml_cfg.get("inference", {})

    adapter_path = _env_str(
        "TRANSLATION_ADAPTER_PATH",
        str(model_yaml.get("adapter_path") or ""),
    )

    model_config = ModelConfig(
        model_name_or_path=_env_str(
            "TRANSLATION_MODEL_NAME_OR_PATH",
            str(model_yaml.get("name_or_path") or DEFAULT_MODEL_NAME),
        ),
        adapter_path=adapter_path or None,
        tokenizer_name_or_path=_env_str(
            "TRANSLATION_TOKENIZER_NAME_OR_PATH",
            str(model_yaml.get("tokenizer_name_or_path") or ""),
        )
        or None,
        load_in_8bit=_env_bool(
            "TRANSLATION_LOAD_IN_8BIT",
            bool(model_yaml.get("load_in_8bit", False)),
        ),
        load_in_4bit=_env_bool(
            "TRANSLATION_LOAD_IN_4BIT",
            bool(model_yaml.get("load_in_4bit", False)),
        ),
    )

    inference_config = InferenceConfig(
        max_new_tokens=_env_int(
            "TRANSLATION_MAX_NEW_TOKENS",
            int(inference_yaml.get("max_new_tokens", 256)),
        ),
        temperature=_env_float(
            "TRANSLATION_TEMPERATURE",
            float(inference_yaml.get("temperature", 0.7)),
        ),
        top_p=_env_float(
            "TRANSLATION_TOP_P",
            float(inference_yaml.get("top_p", 0.9)),
        ),
        top_k=_env_int(
            "TRANSLATION_TOP_K",
            int(inference_yaml.get("top_k", 50)),
        ),
        repetition_penalty=_env_float(
            "TRANSLATION_REPETITION_PENALTY",
            float(inference_yaml.get("repetition_penalty", 1.1)),
        ),
        do_sample=_env_bool(
            "TRANSLATION_DO_SAMPLE",
            bool(inference_yaml.get("do_sample", True)),
        ),
        device=_env_str(
            "TRANSLATION_DEVICE",
            str(inference_yaml.get("device", "auto")),
        ),
    )

    logger.info(
        "Translation config resolved (model='%s', device='%s')",
        model_config.model_name_or_path,
        inference_config.device,
    )
    return model_config, inference_config
