"""Resolve and apply Hugging Face authentication from application settings."""

from __future__ import annotations

import logging
import os
from functools import lru_cache

logger = logging.getLogger(__name__)


@lru_cache
def resolve_huggingface_token() -> str | None:
    """Return the configured Hugging Face token, if any.

    Resolution order:
      1. ``HUGGINGFACE_TOKEN`` from :class:`~backend.config.settings.Settings`
      2. ``HUGGINGFACE_TOKEN`` / ``HF_TOKEN`` / ``HUGGINGFACE_HUB_TOKEN`` env vars
    """
    from backend.config.settings import get_settings

    settings = get_settings()
    for candidate in (
        settings.huggingface_token,
        os.environ.get("HUGGINGFACE_TOKEN"),
        os.environ.get("HF_TOKEN"),
        os.environ.get("HUGGINGFACE_HUB_TOKEN"),
    ):
        if candidate and candidate.strip():
            return candidate.strip()
    return None


def configure_huggingface_auth() -> str | None:
    """Propagate the app token to env vars read by huggingface_hub / transformers.

    Does not override an explicitly configured ``HF_TOKEN`` or
    ``HUGGINGFACE_HUB_TOKEN``.
    """
    token = resolve_huggingface_token()
    if not token:
        logger.debug("No Hugging Face token configured (HUGGINGFACE_TOKEN).")
        return None

    if not os.environ.get("HF_TOKEN"):
        os.environ["HF_TOKEN"] = token
    if not os.environ.get("HUGGINGFACE_HUB_TOKEN"):
        os.environ["HUGGINGFACE_HUB_TOKEN"] = token

    logger.info("Hugging Face authentication configured from HUGGINGFACE_TOKEN.")
    return token


def hf_pretrained_kwargs() -> dict[str, str]:
    """Keyword arguments for ``transformers`` ``from_pretrained`` calls."""
    token = resolve_huggingface_token()
    return {"token": token} if token else {}


def huggingface_env_vars() -> dict[str, str]:
    """Env vars to pass to remote GPU workers for model download/training."""
    token = resolve_huggingface_token()
    if not token:
        return {}
    return {
        "HUGGINGFACE_TOKEN": token,
        "HF_TOKEN": token,
    }
