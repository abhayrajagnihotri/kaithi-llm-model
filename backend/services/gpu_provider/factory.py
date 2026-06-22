"""GPU provider factory — select implementation from GPU_PROVIDER env."""

from __future__ import annotations

from functools import lru_cache

from backend.config.settings import get_settings
from backend.services.gpu_provider.aws import AwsGpuProvider
from backend.services.gpu_provider.base import GpuProvider
from backend.services.gpu_provider.digitalocean import DigitalOceanGpuProvider
from backend.services.gpu_provider.local import LocalGpuProvider

_PROVIDERS: dict[str, type[GpuProvider]] = {
    "local": LocalGpuProvider,
    "digitalocean": DigitalOceanGpuProvider,
    "aws": AwsGpuProvider,
}

# RunPod is available via services.gpu factory for multi-cloud orchestration.


@lru_cache
def get_gpu_provider() -> GpuProvider:
    settings = get_settings()
    name = settings.gpu_provider.strip().lower()
    provider_cls = _PROVIDERS.get(name)
    if provider_cls is None:
        raise ValueError(
            f"Unknown GPU_PROVIDER '{name}'. Supported: {', '.join(sorted(_PROVIDERS))}."
        )
    return provider_cls()


def reset_gpu_provider() -> None:
    """Clear cached provider (tests)."""
    get_gpu_provider.cache_clear()


def is_gpu_provider_configured(provider_name: str, settings=None) -> bool:
    """Return True when required credentials exist for the selected provider."""
    if settings is None:
        settings = get_settings()
    name = provider_name.strip().lower()
    if name == "local":
        return True
    if name == "digitalocean":
        return bool(settings.do_token.strip())
    if name == "aws":
        return bool(settings.aws_access_key_id.strip() and settings.aws_secret_access_key.strip())
    if name == "runpod":
        return bool(getattr(settings, "runpod_api_key", "").strip())
    return False


def get_gpu_provider_info() -> dict[str, str | bool]:
    """Resolve active provider from env without calling cloud APIs."""
    settings = get_settings()
    name = settings.gpu_provider.strip().lower()
    if name not in _PROVIDERS:
        return {"provider": name, "configured": False}
    return {"provider": name, "configured": is_gpu_provider_configured(name, settings)}
