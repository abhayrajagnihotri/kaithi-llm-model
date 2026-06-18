"""Local GPU provider — dispatches to Celery on the current cluster."""

from __future__ import annotations

import logging

from backend.config.settings import get_settings
from backend.services.gpu_provider.base import GpuInstance, GpuInstanceState, GpuInstanceStatus, GpuProvider

logger = logging.getLogger(__name__)

_LOCAL_INSTANCE_ID = "local"


class LocalGpuProvider(GpuProvider):
    """Default provider: training runs on locally attached Celery GPU workers."""

    provider_name = "local"

    def create_gpu_instance(self) -> GpuInstance:
        settings = get_settings()
        return GpuInstance(
            instance_id=_LOCAL_INSTANCE_ID,
            provider=self.provider_name,
            region="local",
            size="local",
            state=GpuInstanceState.READY,
            metadata={"simulation": str(settings.training_simulation)},
        )

    def configure_environment(self, *, job_db_id: str) -> dict[str, str]:
        settings = get_settings()
        return {
            "TRAINING_JOB_ID": job_db_id,
            "TRAINING_SIMULATION": str(settings.training_simulation).lower(),
            "GPU_PROVIDER": "local",
        }

    def deploy_training_worker(self, instance: GpuInstance, env: dict[str, str]) -> None:
        logger.debug("Local provider: worker deployment is a no-op (use docker-compose gpu_worker).")

    def submit_training_job(self, job_db_id: str, instance: GpuInstance) -> None:
        from backend.workers.gpu_training_tasks import run_gpu_training_job

        try:
            run_gpu_training_job.delay(job_db_id)
            logger.info("Dispatched GPU training task for job %s (local Celery)", job_db_id)
        except Exception as exc:
            logger.warning(
                "Could not queue GPU worker (%s) — running synchronously.", exc
            )
            run_gpu_training_job(job_db_id)

    def get_instance_status(self, instance_id: str) -> GpuInstanceStatus:
        return GpuInstanceStatus(
            instance_id=instance_id,
            state=GpuInstanceState.READY,
            message="Local Celery worker cluster",
        )

    def terminate_instance(self, instance_id: str) -> None:
        logger.debug("Local provider: terminate_instance is a no-op.")
