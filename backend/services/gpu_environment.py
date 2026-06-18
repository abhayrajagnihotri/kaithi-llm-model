"""GPU environment detection — dynamic CUDA/GPU introspection."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GpuInfo:
    available: bool
    device_count: int
    device_name: str | None
    total_memory_gb: float | None
    cuda_version: str | None
    simulation_mode: bool

    def to_dict(self) -> dict:
        return asdict(self)


def detect_gpu(*, simulation_mode: bool = False) -> GpuInfo:
    """Detect GPU availability without hardcoding device type."""
    if simulation_mode:
        return GpuInfo(
            available=False,
            device_count=0,
            device_name=None,
            total_memory_gb=None,
            cuda_version=None,
            simulation_mode=True,
        )

    try:
        import torch
    except ImportError:
        logger.warning("PyTorch not installed — GPU unavailable.")
        return GpuInfo(
            available=False,
            device_count=0,
            device_name=None,
            total_memory_gb=None,
            cuda_version=None,
            simulation_mode=False,
        )

    cuda_available = torch.cuda.is_available()
    device_count = torch.cuda.device_count() if cuda_available else 0
    device_name = None
    total_memory_gb = None
    cuda_version = getattr(torch.version, "cuda", None)

    if cuda_available and device_count > 0:
        props = torch.cuda.get_device_properties(0)
        device_name = props.name
        total_memory_gb = round(props.total_memory / (1024**3), 2)

    return GpuInfo(
        available=cuda_available,
        device_count=device_count,
        device_name=device_name,
        total_memory_gb=total_memory_gb,
        cuda_version=cuda_version,
        simulation_mode=False,
    )


def require_gpu(*, simulation_mode: bool = False) -> GpuInfo:
    """Return GPU info or raise if GPU is required but unavailable."""
    info = detect_gpu(simulation_mode=simulation_mode)
    if not info.available and not info.simulation_mode:
        raise RuntimeError(
            "GPU unavailable. Set TRAINING_SIMULATION=true for local dev, "
            "or run on a CUDA-capable machine."
        )
    return info
