"""Abstract GPU provider driver.

Every cloud provider (AWS, DigitalOcean, RunPod, ...) implements this single
interface. The orchestration layer depends only on this contract, never on a
concrete provider — adding a provider means adding one subclass and registering
it in the factory.
"""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod

from backend.gpu.domain import (
    GpuHardware,
    GpuMetrics,
    GpuProviderError,
    ProviderCredentials,
    ProviderInstance,
    ProviderState,
    SpawnRequest,
)

logger = logging.getLogger(__name__)

_READY_STATES = {ProviderState.READY, ProviderState.RUNNING}
_FAILED_STATES = {ProviderState.TERMINATED, ProviderState.ERROR}


class GpuProvider(ABC):
    """Cloud-agnostic GPU instance lifecycle driver."""

    provider_name: str = "base"

    def __init__(self, credentials: ProviderCredentials) -> None:
        self.creds = credentials

    # --- Validation --------------------------------------------------------

    @abstractmethod
    def validate_connection(self) -> dict:
        """Make a real, lightweight authenticated API call to verify credentials.

        Returns ``{"ok": bool, "message": str, "details": {...}}``. Implementations
        must hit the live cloud API (e.g. AWS STS GetCallerIdentity, DO GET /account,
        RunPod ``myself``) — never a stubbed/simulated response.
        """

    # --- Lifecycle ---------------------------------------------------------

    @abstractmethod
    def create_instance(self, request: SpawnRequest) -> ProviderInstance:
        """Provision a new GPU machine. Returns immediately with a handle."""

    @abstractmethod
    def start_instance(self, instance_id: str) -> None:
        """Power on a previously stopped instance."""

    @abstractmethod
    def stop_instance(self, instance_id: str) -> None:
        """Power off an instance without destroying it (billing may continue)."""

    @abstractmethod
    def restart_instance(self, instance_id: str) -> None:
        """Reboot an instance."""

    @abstractmethod
    def terminate_instance(self, instance_id: str) -> None:
        """Destroy an instance permanently."""

    @abstractmethod
    def get_status(self, instance_id: str) -> ProviderInstance:
        """Poll the cloud API for current state + networking."""

    def get_instance_status(self, instance_id: str) -> ProviderInstance:
        """Alias for ``get_status`` (lifecycle API naming)."""
        return self.get_status(instance_id)

    def list_instances(self, *, tag: str = "kaithi-gpu-worker") -> list[ProviderInstance]:
        """List cloud instances managed by this platform. Override per provider."""
        return []

    def destroy_instance(self, instance_id: str) -> None:
        """Alias for ``terminate_instance``."""
        self.terminate_instance(instance_id)

    # --- Telemetry ---------------------------------------------------------

    @abstractmethod
    def get_metrics(self, instance: ProviderInstance) -> GpuMetrics:
        """Return a live GPU metrics snapshot for the instance."""

    def get_hardware(self, instance: ProviderInstance) -> GpuHardware:
        """Probe physical GPU details. Default: unknown (override per provider)."""
        return GpuHardware()

    # --- Shared helpers ----------------------------------------------------

    def wait_until_ready(
        self,
        instance: ProviderInstance,
        *,
        timeout_seconds: int = 600,
        poll_seconds: int = 15,
    ) -> ProviderInstance:
        """Block until the instance reports READY/RUNNING or fail loudly."""
        deadline = time.time() + timeout_seconds
        last_state = instance.state
        while time.time() < deadline:
            status = self.get_status(instance.instance_id)
            instance.state = status.state
            instance.public_ip = status.public_ip or instance.public_ip
            instance.private_ip = status.private_ip or instance.private_ip
            last_state = status.state
            if status.state in _READY_STATES and instance.public_ip:
                return instance
            if status.state in _FAILED_STATES:
                raise GpuProviderError(
                    f"{self.provider_name} instance {instance.instance_id} "
                    f"entered terminal state {status.state.value}."
                )
            time.sleep(poll_seconds)
        raise GpuProviderError(
            f"{self.provider_name} instance {instance.instance_id} did not become ready "
            f"within {timeout_seconds}s (last state: {last_state.value})."
        )
