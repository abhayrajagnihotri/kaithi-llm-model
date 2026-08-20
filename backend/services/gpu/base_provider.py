"""Common GPU cloud provider interface — training orchestrator uses only this layer."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class GpuInstanceState(str, Enum):
    PENDING = "pending"
    PROVISIONING = "provisioning"
    RUNNING = "running"
    READY = "ready"
    STOPPING = "stopping"
    TERMINATED = "terminated"
    ERROR = "error"


@dataclass
class GpuInstanceInfo:
    """Metadata for a provisioned GPU machine."""

    instance_id: str
    provider: str
    region: str
    instance_type: str
    public_ip: str | None = None
    private_ip: str | None = None
    state: GpuInstanceState = GpuInstanceState.PENDING
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class GpuInstanceStatus:
    instance_id: str
    state: GpuInstanceState
    message: str = ""
    public_ip: str | None = None


@dataclass
class GpuDetails:
    gpu_model: str
    vram_gb: float | None = None
    cuda_version: str | None = None
    driver_version: str | None = None
    raw_output: str = ""


@dataclass
class ProviderCredentials:
    """Decrypted credentials for a cloud provider."""

    provider_name: str
    access_key: str | None = None
    secret_key: str | None = None
    api_token: str | None = None
    region: str | None = None
    extra: dict[str, str] = field(default_factory=dict)


class BaseGpuProvider(ABC):
    """Cloud-agnostic GPU lifecycle — add new providers by subclassing."""

    provider_name: str = "local"

    @abstractmethod
    def create_instance(
        self,
        *,
        instance_type: str,
        region: str,
        gpu_name: str,
        job_id: str,
    ) -> GpuInstanceInfo:
        """Provision a GPU machine for a specific training job."""

    @abstractmethod
    def configure_instance(self, instance: GpuInstanceInfo) -> GpuDetails:
        """Verify GPU environment (nvidia-smi) and return hardware details."""

    @abstractmethod
    def get_instance_status(self, instance_id: str) -> GpuInstanceStatus:
        """Poll cloud API for instance health."""

    @abstractmethod
    def get_gpu_details(self, instance: GpuInstanceInfo) -> GpuDetails:
        """Return GPU hardware details from the running instance."""

    @abstractmethod
    def execute_command(self, instance: GpuInstanceInfo, command: str, *, timeout: int = 300) -> str:
        """Run a shell command on the remote GPU instance."""

    @abstractmethod
    def deploy_training_worker(
        self,
        instance: GpuInstanceInfo,
        *,
        env: dict[str, str],
        worker_image: str,
    ) -> None:
        """Bootstrap Docker + kaithi-training-worker on the GPU machine."""

    @abstractmethod
    def terminate_instance(self, instance_id: str) -> None:
        """Destroy or stop the GPU machine."""

    def wait_until_ready(
        self,
        instance: GpuInstanceInfo,
        *,
        timeout_seconds: int = 600,
        poll_seconds: int = 15,
    ) -> GpuInstanceInfo:
        """Poll until instance reaches READY state."""
        import time

        deadline = time.time() + timeout_seconds
        while time.time() < deadline:
            status = self.get_instance_status(instance.instance_id)
            instance.state = status.state
            instance.public_ip = status.public_ip or instance.public_ip
            if status.state == GpuInstanceState.READY:
                return instance
            if status.state in {GpuInstanceState.TERMINATED, GpuInstanceState.ERROR}:
                raise RuntimeError(
                    f"Instance {instance.instance_id} entered {status.state.value}: {status.message}"
                )
            time.sleep(poll_seconds)
        raise RuntimeError(
            f"Instance {instance.instance_id} did not become ready within {timeout_seconds}s."
        )
