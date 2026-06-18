"""GPU orchestration — provisions cloud GPU workers and dispatches training jobs."""

from __future__ import annotations

import logging

from backend.config.settings import get_settings
from backend.services.gpu_provider.base import GpuInstance, GpuProvider
from backend.services.gpu_provider.factory import get_gpu_provider

logger = logging.getLogger(__name__)

_active_cloud_instance: GpuInstance | None = None


class GpuOrchestratorService:
    """Bridge between training_job_service and cloud/local GPU providers."""

    def __init__(self, provider: GpuProvider | None = None) -> None:
        self._provider = provider or get_gpu_provider()

    @property
    def provider_name(self) -> str:
        return self._provider.provider_name

    def dispatch_training(self, job_db_id: str) -> None:
        """Prepare GPU infrastructure (if needed) and submit the training job."""
        global _active_cloud_instance
        settings = get_settings()

        if settings.gpu_provider.strip().lower() == "local":
            self._provider.submit_training_job(job_db_id, self._provider.create_gpu_instance())
            return

        logger.info(
            "Orchestrating GPU training job %s via provider=%s",
            job_db_id,
            self._provider.provider_name,
        )
        instance = self._provider.create_gpu_instance()
        env = self._provider.configure_environment(job_db_id=job_db_id)
        self._provider.deploy_training_worker(instance, env)
        self._provider.submit_training_job(job_db_id, instance)
        _active_cloud_instance = instance

    @staticmethod
    def get_active_instance() -> GpuInstance | None:
        return _active_cloud_instance

    @staticmethod
    def terminate_active_instance() -> None:
        global _active_cloud_instance
        if _active_cloud_instance is None:
            return
        provider = get_gpu_provider()
        provider.terminate_instance(_active_cloud_instance.instance_id)
        _active_cloud_instance = None
