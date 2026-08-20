"""Download and cache model checkpoints from object storage for inference."""

from __future__ import annotations

import logging
from pathlib import Path

from backend.config.settings import get_settings
from backend.services.storage import StorageError, download_prefix, get_storage_service

logger = logging.getLogger(__name__)

_MODEL_MARKERS = (
    "config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "pytorch_model.bin",
    "model.safetensors",
)


def _cache_dir_for_prefix(storage_prefix: str) -> Path:
    settings = get_settings()
    safe = storage_prefix.strip("/").replace("/", "__")
    return Path(settings.model_cache_root) / safe


def _has_checkpoint_files(directory: Path) -> bool:
    if not directory.is_dir():
        return False
    names = {path.name for path in directory.rglob("*") if path.is_file()}
    return any(marker in names for marker in _MODEL_MARKERS) or bool(names)


def resolve_checkpoint_path(storage_prefix: str, *, force_refresh: bool = False) -> Path:
    """Return a local directory containing the model checkpoint.

    Downloads from DigitalOcean Spaces (or local storage root) on first use and
    caches under ``MODEL_CACHE_ROOT``. Never exposes storage credentials.
    """
    normalized = storage_prefix.strip("/")
    if not normalized:
        raise StorageError("Model checkpoint path is empty.")

    local_path = Path(normalized)
    if local_path.is_dir() and _has_checkpoint_files(local_path):
        return local_path.resolve()

    settings = get_settings()
    if settings.storage_backend == "local":
        absolute = Path(settings.local_storage_root) / normalized
        if absolute.is_dir() and _has_checkpoint_files(absolute):
            return absolute.resolve()

    cache_dir = _cache_dir_for_prefix(normalized)
    if not force_refresh and _has_checkpoint_files(cache_dir):
        logger.debug("Using cached checkpoint at %s", cache_dir)
        return cache_dir.resolve()

    logger.info("Downloading model checkpoint from storage prefix %s", normalized)
    return download_prefix(normalized, cache_dir).resolve()
