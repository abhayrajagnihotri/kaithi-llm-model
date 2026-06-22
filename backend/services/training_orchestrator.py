"""Multi-cloud training orchestrator — full GPU lifecycle management."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from backend.config.settings import get_settings
from backend.models.gpu_instance import GpuInstanceRecord, GpuInstanceStatus
from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.cloud_provider_service import CloudProviderService
from backend.services.gpu.base_provider import GpuInstanceInfo, GpuInstanceState
from backend.services.gpu.factory import create_provider
from backend.services.training_worker_client import TrainingWorkerClient

logger = logging.getLogger(__name__)


class TrainingOrchestratorService:
    """Orchestrates provisioning, training, monitoring, and cleanup."""

    def __init__(self) -> None:
        self._cloud = CloudProviderService()

    def run(self, db: Session, job_db_id: str) -> dict:
        job = db.get(TrainingJob, job_db_id)
        if job is None:
            return {"success": False, "error": "Training job not found"}

        provider_name = (job.provider or "local").lower()
        if provider_name == "local":
            return self._run_local(db, job)

        return self._run_cloud(db, job, provider_name)

    def _run_local(self, db: Session, job: TrainingJob) -> dict:
        from backend.services.gpu_training_pipeline import GpuTrainingPipelineService

        result = GpuTrainingPipelineService().run(db, job.id)
        return result

    def _run_cloud(self, db: Session, job: TrainingJob, provider_name: str) -> dict:
        settings = get_settings()
        instance_record: GpuInstanceRecord | None = None
        cloud_instance: GpuInstanceInfo | None = None
        provider = None

        try:
            self._set_status(job, TrainingJobStatus.PROVISIONING_GPU, 2.0)
            catalog = self._cloud.get_catalog_entry(db, job.gpu_catalog_id or "")
            if catalog is None:
                return self._fail(db, job, "GPU catalog entry not found.")

            cloud_provider = self._cloud.get_provider_record(db, job.cloud_provider_id or "")
            provider = create_provider(provider_name, cloud_provider_record=cloud_provider)

            cloud_instance = provider.create_instance(
                instance_type=catalog.instance_type,
                region=catalog.region,
                gpu_name=catalog.gpu_name,
                job_id=job.job_id,
            )

            instance_record = self._cloud.create_instance_record(
                db,
                provider=provider_name,
                provider_id=job.cloud_provider_id,
                catalog_id=job.gpu_catalog_id,
                instance_id=cloud_instance.instance_id,
                gpu_type=catalog.gpu_name,
                region=catalog.region,
                hourly_cost=catalog.hourly_cost,
                training_job_id=job.id,
            )
            job.gpu_instance_id = instance_record.id
            job.gpu_type = catalog.gpu_name
            self._append_log(job, f"Provisioning {provider_name} GPU: {catalog.gpu_name}")
            db.commit()

            self._set_status(job, TrainingJobStatus.CONFIGURING_ENVIRONMENT, 8.0)
            env = self._build_worker_env(job, settings)
            worker_image = settings.gpu_worker_docker_image or "kaithi-training-worker:latest"
            provider.deploy_training_worker(cloud_instance, env=env, worker_image=worker_image)

            status = provider.get_instance_status(cloud_instance.instance_id)
            cloud_instance.public_ip = status.public_ip
            cloud_instance.state = status.state

            gpu_details = provider.configure_instance(cloud_instance)
            self._cloud.update_instance_record(
                db,
                instance_record,
                ip_address=cloud_instance.public_ip,
                status=GpuInstanceStatus.READY,
                gpu_details_json=json.dumps(
                    {
                        "gpu_model": gpu_details.gpu_model,
                        "vram_gb": gpu_details.vram_gb,
                        "cuda_version": gpu_details.cuda_version,
                        "driver_version": gpu_details.driver_version,
                    }
                ),
            )
            self._append_log(
                job,
                f"GPU ready: {gpu_details.gpu_model}, VRAM={gpu_details.vram_gb}GB, "
                f"CUDA={gpu_details.cuda_version}",
            )
            db.commit()

            if not cloud_instance.public_ip:
                return self._fail(db, job, "GPU instance has no public IP for worker communication.")

            self._set_status(job, TrainingJobStatus.STARTING_TRAINING, 12.0)
            self._cloud.update_instance_record(
                db, instance_record, status=GpuInstanceStatus.TRAINING
            )

            training_config = self._parse_training_config(job)
            dataset_info = {
                "dataset_version": job.dataset_version,
                "dataset_version_id": job.dataset_version_id,
            }

            client = TrainingWorkerClient.from_ip(cloud_instance.public_ip)
            client.start_training(
                job_id=job.id,
                model=job.model_name or settings.model_name,
                dataset=dataset_info,
                training_config=training_config,
            )
            self._append_log(job, "Training worker started on remote GPU.")
            db.commit()

            return self._monitor_remote_training(
                db, job, client, provider, cloud_instance, instance_record
            )
        except Exception as exc:
            logger.exception("Cloud training orchestration failed for %s", job.job_id)
            db.rollback()
            job = db.get(TrainingJob, job.id)
            if job:
                self._fail(db, job, str(exc))
            if provider and cloud_instance:
                self._cleanup(db, job, provider, cloud_instance, instance_record)
            return {"success": False, "error": str(exc)}

    def _monitor_remote_training(
        self,
        db: Session,
        job: TrainingJob,
        client: TrainingWorkerClient,
        provider,
        cloud_instance: GpuInstanceInfo,
        instance_record: GpuInstanceRecord | None,
    ) -> dict:
        settings = get_settings()
        poll_seconds = settings.gpu_worker_poll_seconds
        deadline = time.time() + 86400  # 24h max

        while time.time() < deadline:
            db.refresh(job)
            if job.status == TrainingJobStatus.CANCELLED:
                client.stop_training(job.id)
                self._cleanup(db, job, provider, cloud_instance, instance_record)
                return {"success": False, "error": "Job cancelled"}

            try:
                status = client.get_status(job.id)
            except Exception as exc:
                logger.warning("Worker status poll failed: %s", exc)
                time.sleep(poll_seconds)
                continue

            remote_status = status.get("status", "")
            job.progress = float(status.get("progress", job.progress))
            job.current_epoch = int(status.get("epoch", job.current_epoch or 0))
            job.total_epochs = int(status.get("total_epochs", job.total_epochs or 0))
            if status.get("loss") is not None:
                job.current_loss = float(status["loss"])
            job.current_step = int(status.get("current_step", job.current_step or 0))
            job.total_steps = status.get("total_steps") or job.total_steps

            status_map = {
                "DATASET_PREPARATION": TrainingJobStatus.DATASET_PREPARATION,
                "LOADING_MODEL": TrainingJobStatus.LOADING_MODEL,
                "TRAINING_RUNNING": TrainingJobStatus.TRAINING_RUNNING,
                "UPLOADING_MODEL": TrainingJobStatus.UPLOADING_MODEL,
                "COMPLETED": TrainingJobStatus.COMPLETED,
                "FAILED": TrainingJobStatus.FAILED,
            }
            if remote_status in status_map:
                job.status = status_map[remote_status]

            try:
                logs = client.get_logs(job.id)
                if logs.get("logs"):
                    job.training_logs = logs["logs"]
            except Exception:
                pass

            db.commit()

            if remote_status in {"COMPLETED", "FAILED"}:
                if remote_status == "COMPLETED":
                    job.completed_at = datetime.now(timezone.utc)
                    if instance_record:
                        self._cloud.update_instance_record(
                            db, instance_record, status=GpuInstanceStatus.COMPLETED
                        )
                    self._cleanup(db, job, provider, cloud_instance, instance_record)
                    return {"success": True, "job_id": job.id}

                error = status.get("error_message", "Remote training failed")
                self._fail(db, job, error)
                self._cleanup(db, job, provider, cloud_instance, instance_record)
                return {"success": False, "error": error}

            time.sleep(poll_seconds)

        self._fail(db, job, "Training timed out after 24 hours.")
        self._cleanup(db, job, provider, cloud_instance, instance_record)
        return {"success": False, "error": "Training timed out"}

    def _cleanup(
        self,
        db: Session,
        job: TrainingJob | None,
        provider,
        cloud_instance: GpuInstanceInfo,
        instance_record: GpuInstanceRecord | None,
    ) -> None:
        settings = get_settings()
        if job:
            self._set_status(job, TrainingJobStatus.CLEANING_RESOURCE, job.progress)
            self._append_log(job, "Cleaning up GPU resources.")
            db.commit()

        try:
            provider.terminate_instance(cloud_instance.instance_id)
            if instance_record:
                self._cloud.update_instance_record(
                    db,
                    instance_record,
                    status=GpuInstanceStatus.TERMINATED,
                    terminated_at=datetime.now(timezone.utc),
                )
        except Exception:
            logger.exception("Failed to terminate GPU instance %s", cloud_instance.instance_id)

    @staticmethod
    def _build_worker_env(job: TrainingJob, settings) -> dict[str, str]:
        env = {
            "TRAINING_JOB_ID": job.id,
            "TRAINING_SIMULATION": "false",
            "GPU_PROVIDER": job.provider or "aws",
            "DATABASE_URL": settings.database_url,
            "REDIS_URL": settings.redis_url,
            "CELERY_BROKER_URL": settings.broker_url,
            "CELERY_RESULT_BACKEND": settings.result_backend,
            "STORAGE_BACKEND": settings.resolved_storage_backend,
            "STORAGE_PROVIDER": settings.resolved_storage_provider,
            "HUGGINGFACE_TOKEN": settings.huggingface_token,
        }
        if settings.resolved_s3_access_key:
            env.update(
                {
                    "S3_ACCESS_KEY": settings.resolved_s3_access_key,
                    "S3_SECRET_KEY": settings.resolved_s3_secret_key,
                    "S3_BUCKET": settings.resolved_s3_bucket,
                    "S3_REGION": settings.resolved_s3_region,
                    "S3_ENDPOINT": settings.resolved_s3_endpoint,
                }
            )
        return env

    @staticmethod
    def _parse_training_config(job: TrainingJob) -> dict:
        if job.training_config_json:
            try:
                return json.loads(job.training_config_json)
            except json.JSONDecodeError:
                pass
        return {}

    @staticmethod
    def _set_status(job: TrainingJob, status: TrainingJobStatus, progress: float) -> None:
        job.status = status
        job.progress = progress
        if job.started_at is None:
            job.started_at = datetime.now(timezone.utc)

    @staticmethod
    def _append_log(job: TrainingJob, message: str) -> None:
        timestamp = datetime.now(timezone.utc).isoformat()
        entry = f"[{timestamp}] {message}"
        job.training_logs = f"{job.training_logs}\n{entry}" if job.training_logs else entry

    def _fail(self, db: Session, job: TrainingJob, message: str) -> dict:
        job.status = TrainingJobStatus.FAILED
        job.error_message = message
        job.completed_at = datetime.now(timezone.utc)
        self._append_log(job, f"FAILED: {message}")
        db.commit()
        try:
            from backend.services.training_lock import get_training_lock

            get_training_lock().release(job.id)
        except Exception:
            pass
        return {"success": False, "error": message}
