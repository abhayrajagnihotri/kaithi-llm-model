"""Local GPU provider — runs training on the local Celery/gpu_worker cluster."""

from __future__ import annotations

import logging

from backend.config.settings import get_settings
from backend.services.gpu.base_provider import (
    BaseGpuProvider,
    GpuDetails,
    GpuInstanceInfo,
    GpuInstanceState,
    GpuInstanceStatus,
)

logger = logging.getLogger(__name__)

_LOCAL_INSTANCE_ID = "local"


class LocalGpuProvider(BaseGpuProvider):
    provider_name = "local"

    def create_instance(
        self,
        *,
        instance_type: str,
        region: str,
        gpu_name: str,
        job_id: str,
    ) -> GpuInstanceInfo:
        settings = get_settings()
        return GpuInstanceInfo(
            instance_id=_LOCAL_INSTANCE_ID,
            provider=self.provider_name,
            region=region or "local",
            instance_type=instance_type or "local",
            state=GpuInstanceState.READY,
            metadata={"gpu_name": gpu_name, "job_id": job_id, "simulation": str(settings.training_simulation)},
        )

    def configure_instance(self, instance: GpuInstanceInfo) -> GpuDetails:
        from backend.services.gpu_environment import detect_gpu

        settings = get_settings()
        info = detect_gpu(simulation_mode=settings.training_simulation)
        return GpuDetails(
            gpu_model=info.device_name or "local",
            vram_gb=info.total_memory_gb,
            cuda_version=info.cuda_version,
            driver_version=info.driver_version,
            raw_output=str(info.to_dict()),
        )

    def get_gpu_details(self, instance: GpuInstanceInfo) -> GpuDetails:
        return self.configure_instance(instance)

    def execute_command(self, instance: GpuInstanceInfo, command: str, *, timeout: int = 300) -> str:
        import subprocess

        result = subprocess.run(
            command, shell=True, capture_output=True, text=True, timeout=timeout, check=False
        )
        return result.stdout or result.stderr

    def deploy_training_worker(
        self,
        instance: GpuInstanceInfo,
        *,
        env: dict[str, str],
        worker_image: str,
    ) -> None:
        logger.debug("Local provider: worker deployment is a no-op (use docker-compose gpu_worker).")

    def get_instance_status(self, instance_id: str) -> GpuInstanceStatus:
        return GpuInstanceStatus(
            instance_id=instance_id,
            state=GpuInstanceState.READY,
            message="Local Celery worker cluster",
        )

    def terminate_instance(self, instance_id: str) -> None:
        logger.debug("Local provider: terminate_instance is a no-op.")
