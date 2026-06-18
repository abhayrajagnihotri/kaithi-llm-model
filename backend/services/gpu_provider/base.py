"""Abstract GPU cloud provider interface."""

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
class GpuInstance:
    """Metadata for a provisioned GPU worker machine."""

    instance_id: str
    provider: str
    region: str
    size: str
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


class GpuProvider(ABC):
    """Cloud-agnostic GPU lifecycle and job submission."""

    provider_name: str = "local"

    @abstractmethod
    def create_gpu_instance(self) -> GpuInstance:
        """Provision a GPU machine (idempotent when an instance already exists)."""

    @abstractmethod
    def configure_environment(self, *, job_db_id: str) -> dict[str, str]:
        """Return environment variables for the training worker on the GPU machine."""

    @abstractmethod
    def deploy_training_worker(self, instance: GpuInstance, env: dict[str, str]) -> None:
        """Bootstrap the remote machine to run training workers."""

    @abstractmethod
    def submit_training_job(self, job_db_id: str, instance: GpuInstance) -> None:
        """Dispatch a training job to the GPU worker."""

    @abstractmethod
    def get_instance_status(self, instance_id: str) -> GpuInstanceStatus:
        """Poll cloud API for instance health."""

    @abstractmethod
    def terminate_instance(self, instance_id: str) -> None:
        """Destroy or stop the GPU machine."""

    def ensure_ready_instance(self) -> GpuInstance:
        """Create and wait until the instance is ready for jobs."""
        instance = self.create_gpu_instance()
        status = self.get_instance_status(instance.instance_id)
        instance.state = status.state
        instance.public_ip = status.public_ip or instance.public_ip
        return instance
