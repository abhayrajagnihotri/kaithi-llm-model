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
    free_memory_gb: float | None
    cuda_version: str | None
    driver_version: str | None
    utilization_pct: float | None
    simulation_mode: bool
    message: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def detect_gpu_extended(*, simulation_mode: bool | None = None) -> GpuInfo:
    """Detect GPU with driver, VRAM, and utilization details."""
    if simulation_mode is None:
        from backend.config.settings import get_settings

        simulation_mode = get_settings().training_simulation

    if simulation_mode:
        return GpuInfo(
            available=False,
            device_count=0,
            device_name=None,
            total_memory_gb=None,
            free_memory_gb=None,
            cuda_version=None,
            driver_version=None,
            utilization_pct=None,
            simulation_mode=True,
            message="Simulation mode — GPU checks skipped.",
        )

    try:
        import torch
    except ImportError:
        return GpuInfo(
            available=False,
            device_count=0,
            device_name=None,
            total_memory_gb=None,
            free_memory_gb=None,
            cuda_version=None,
            driver_version=None,
            utilization_pct=None,
            simulation_mode=False,
            message="PyTorch not installed.",
        )

    cuda_available = torch.cuda.is_available()
    device_count = torch.cuda.device_count() if cuda_available else 0
    device_name = None
    total_memory_gb = None
    free_memory_gb = None
    utilization_pct = None
    cuda_version = getattr(torch.version, "cuda", None)
    driver_version = None

    if cuda_available and device_count > 0:
        props = torch.cuda.get_device_properties(0)
        device_name = props.name
        total_memory_gb = round(props.total_memory / (1024**3), 2)
        try:
            free_bytes, _total_bytes = torch.cuda.mem_get_info(0)
            free_memory_gb = round(free_bytes / (1024**3), 2)
        except Exception:
            free_memory_gb = total_memory_gb

    driver_version = _detect_driver_version()

    return GpuInfo(
        available=cuda_available,
        device_count=device_count,
        device_name=device_name,
        total_memory_gb=total_memory_gb,
        free_memory_gb=free_memory_gb,
        cuda_version=cuda_version,
        driver_version=driver_version,
        utilization_pct=utilization_pct,
        simulation_mode=False,
        message="GPU available." if cuda_available else "No CUDA GPU detected.",
    )


def detect_gpu(*, simulation_mode: bool = False) -> GpuInfo:
    """Detect GPU availability without hardcoding device type."""
    info = detect_gpu_extended(simulation_mode=simulation_mode)
    return info


def _detect_driver_version() -> str | None:
    import subprocess

    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip().splitlines()[0]
    except Exception:
        pass
    return None


def require_gpu(*, simulation_mode: bool = False) -> GpuInfo:
    """Return GPU info or raise if GPU is required but unavailable."""
    info = detect_gpu(simulation_mode=simulation_mode)
    if not info.available and not info.simulation_mode:
        raise RuntimeError(
            "GPU unavailable. Set TRAINING_SIMULATION=true for local dev, "
            "or run on a CUDA-capable machine."
        )
    return info
