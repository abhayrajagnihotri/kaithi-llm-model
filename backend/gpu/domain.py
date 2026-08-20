"""Shared, provider-agnostic value objects for GPU lifecycle management.

These types form the contract between provider drivers and the orchestration layer.
Nothing here imports SQLAlchemy or FastAPI — keep it a pure domain module.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional


class ProviderState(str, Enum):
    """Normalised instance state reported by a provider driver.

    The manager maps these onto the persisted ``GpuInstanceStatus`` lifecycle.
    """

    PENDING = "pending"
    PROVISIONING = "provisioning"
    BOOTING = "booting"
    RUNNING = "running"
    READY = "ready"
    STOPPING = "stopping"
    STOPPED = "stopped"
    TERMINATED = "terminated"
    ERROR = "error"


class GpuPurpose(str, Enum):
    TRAINING = "TRAINING"
    INFERENCE = "INFERENCE"


@dataclass
class ProviderCredentials:
    """Decrypted credentials + configuration for a single cloud provider."""

    provider_name: str
    access_key: Optional[str] = None
    secret_key: Optional[str] = None
    api_token: Optional[str] = None
    region: Optional[str] = None
    extra: dict[str, str] = field(default_factory=dict)

    def require(self, *fields: str) -> None:
        """Raise a clear error if any required field is missing."""
        missing = [f for f in fields if not getattr(self, f, None) and not self.extra.get(f)]
        if missing:
            raise GpuProviderError(
                f"{self.provider_name}: missing required credential(s): {', '.join(missing)}"
            )


@dataclass
class SpawnRequest:
    """Everything a provider needs to create one GPU instance."""

    instance_type: str
    region: str
    gpu_name: str
    purpose: GpuPurpose = GpuPurpose.TRAINING
    name: Optional[str] = None
    # Correlation id used for tagging/naming the cloud resource.
    ref: str = ""
    # Optional catalog metadata (accelerator type, SKU hints, etc.).
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProviderInstance:
    """A provider's view of one instance (no DB identity)."""

    instance_id: str
    provider: str
    region: str
    instance_type: str
    state: ProviderState = ProviderState.PENDING
    public_ip: Optional[str] = None
    private_ip: Optional[str] = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class GpuHardware:
    """Physical GPU details probed from the running machine."""

    gpu_model: str = "unknown"
    vram_gb: Optional[float] = None
    cuda_version: Optional[str] = None
    driver_version: Optional[str] = None
    raw_output: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "gpu_model": self.gpu_model,
            "vram_gb": self.vram_gb,
            "cuda_version": self.cuda_version,
            "driver_version": self.driver_version,
        }


@dataclass
class GpuMetrics:
    """A single sampled metrics snapshot for an instance."""

    gpu_utilization_pct: Optional[float] = None
    memory_used_mb: Optional[float] = None
    memory_total_mb: Optional[float] = None
    temperature_c: Optional[float] = None
    power_watts: Optional[float] = None
    captured_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    available: bool = True
    message: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "gpu_utilization_pct": self.gpu_utilization_pct,
            "memory_used_mb": self.memory_used_mb,
            "memory_total_mb": self.memory_total_mb,
            "temperature_c": self.temperature_c,
            "power_watts": self.power_watts,
            "captured_at": self.captured_at.isoformat(),
            "available": self.available,
            "message": self.message,
        }


class GpuProviderError(RuntimeError):
    """Raised for any provider-level failure (auth, API, SSH, unsupported op)."""
