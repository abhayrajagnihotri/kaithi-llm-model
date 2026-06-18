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
