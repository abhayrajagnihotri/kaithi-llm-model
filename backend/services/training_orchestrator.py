"""Training orchestrator — attaches training to an admin-managed pool GPU.

GPUs are created and lifecycle-managed independently in the Admin GPU dashboard
(``backend/gpu``). Training no longer provisions or destroys GPUs; it *attaches*
to a GPU the admin selected from the pool, runs the workload, then releases the
GPU back to READY so it can be reused.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from backend.config.settings import get_settings
from backend.gpu.services.gpu_manager import GpuManager, GpuManagerError
from backend.gpu.services.worker_env import build_training_worker_env
from backend.models.gpu_instance import GpuInstanceRecord, GpuInstanceStatus
from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.training_worker_client import TrainingWorkerClient

logger = logging.getLogger(__name__)

_READY_STATES = {GpuInstanceStatus.READY, GpuInstanceStatus.RUNNING}


class TrainingOrchestratorService:
    """Attaches a training job to a pool GPU, monitors it, then releases the GPU."""

    def __init__(self) -> None:
        self._manager = GpuManager()

    def run(self, db: Session, job_db_id: str) -> dict:
        job = db.get(TrainingJob, job_db_id)
        if job is None:
            return {"success": False, "error": "Training job not found"}

        provider_name = (job.provider or "local").lower()
        if provider_name == "local":
            return self._run_local(db, job)

        return self._run_on_pool_gpu(db, job)

    def _run_local(self, db: Session, job: TrainingJob) -> dict:
        from backend.services.gpu_training_pipeline import GpuTrainingPipelineService

        result = GpuTrainingPipelineService().run(db, job.id)
        return result

    def _run_on_pool_gpu(self, db: Session, job: TrainingJob) -> dict:
        settings = get_settings()
        record: GpuInstanceRecord | None = None
        try:
            if not job.gpu_instance_id:
                return self._fail(
                    db,
                    job,
                    "No GPU selected. Create/select a GPU in the Admin GPU dashboard "
                    "before starting training.",
                )

            record = db.get(GpuInstanceRecord, job.gpu_instance_id)
            if record is None:
                return self._fail(db, job, "Selected GPU instance no longer exists.")

            self._set_status(job, TrainingJobStatus.DATASET_PREPARATION, 10.0)
            self._append_log(job, "Pre-flight validation passed.")
            db.commit()

            self._set_status(job, TrainingJobStatus.PROVISIONING_GPU, 12.0)
            self._append_log(job, f"Attaching to pool GPU {record.gpu_type} ({record.provider}).")
            db.commit()

            ip_address = self._ensure_instance_ready(db, job, record)
            if not ip_address:
                return self._fail(db, job, "GPU has no reachable IP for worker communication.")

            # Mark the GPU busy and bind it to this job.
            record.status = GpuInstanceStatus.RUNNING
            record.training_job_id = job.id
            db.commit()

            self._set_status(job, TrainingJobStatus.STARTING_TRAINING, 12.0)
            job.gpu_type = record.gpu_type or job.gpu_type
            training_config = self._parse_training_config(job)
            dataset_info = {
                "dataset_version": job.dataset_version,
                "dataset_version_id": job.dataset_version_id,
            }

            client = TrainingWorkerClient.from_ip(ip_address)
            worker_env = build_training_worker_env(
                purpose=record.purpose.value if hasattr(record.purpose, "value") else str(record.purpose or "TRAINING"),
                provider=record.provider,
            )
            worker_env["MODEL_NAME"] = job.model_name or settings.model_name
            worker_env["TRAINING_CONFIG"] = json.dumps(training_config)
            client.start_training(
                job_id=job.id,
                model=job.model_name or settings.model_name,
                dataset=dataset_info,
                training_config=training_config,
                worker_env=worker_env,
            )
            self._append_log(job, "Training worker started on pool GPU.")
            db.commit()

            return self._monitor_remote_training(db, job, client, record)
        except Exception as exc:
            logger.exception("Training orchestration failed for %s", job.job_id)
            db.rollback()
            job = db.get(TrainingJob, job.id)
            if job:
                self._fail(db, job, str(exc))
            if record is not None:
                self._release_gpu(db, record.id)
            return {"success": False, "error": str(exc)}

    def _ensure_instance_ready(
        self, db: Session, job: TrainingJob, record: GpuInstanceRecord
    ) -> str | None:
        """Bring a pool GPU to a READY state and return its IP (start it if stopped)."""
        settings = get_settings()

        if record.status == GpuInstanceStatus.STOPPED:
            self._append_log(job, "GPU is stopped — powering on.")
            db.commit()
            try:
                self._manager.start(db, record.id)
            except GpuManagerError as exc:
                raise RuntimeError(f"Failed to start GPU: {exc}") from exc

        self._set_status(job, TrainingJobStatus.CONFIGURING_ENVIRONMENT, 8.0)
        deadline = time.time() + settings.gpu_instance_ready_timeout_seconds
        poll_seconds = max(getattr(settings, "gpu_worker_poll_seconds", 15), 5)

        while time.time() < deadline:
            self._manager.refresh_status(db, record.id)
            db.refresh(record)
            if record.status in {GpuInstanceStatus.FAILED, GpuInstanceStatus.TERMINATED}:
                raise RuntimeError(
                    f"GPU entered terminal state {record.status.value} during startup."
                )
            if record.status in _READY_STATES and record.ip_address:
                return record.ip_address
            time.sleep(poll_seconds)

        return record.ip_address

    def _monitor_remote_training(
        self,
        db: Session,
        job: TrainingJob,
        client: TrainingWorkerClient,
        record: GpuInstanceRecord,
    ) -> dict:
        settings = get_settings()
        poll_seconds = settings.gpu_worker_poll_seconds
        deadline = time.time() + 86400  # 24h max

        while time.time() < deadline:
            db.refresh(job)
            if job.status == TrainingJobStatus.CANCELLED:
                try:
                    client.stop_training(job.id)
                except Exception:  # noqa: BLE001
                    pass
                self._release_gpu(db, record.id)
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
            if status.get("gpu_utilization_pct") is not None:
                job.gpu_utilization_pct = float(status["gpu_utilization_pct"])
            if status.get("memory_used_mb") is not None:
                job.memory_used_mb = float(status["memory_used_mb"])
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

            try:
                metrics = self._manager.get_metrics(db, record.id, persist=False)
                if metrics.get("gpu_utilization_pct") is not None:
                    job.gpu_utilization_pct = float(metrics["gpu_utilization_pct"])
                if metrics.get("memory_used_mb") is not None:
                    job.memory_used_mb = float(metrics["memory_used_mb"])
            except Exception:
                pass

            db.commit()

            if remote_status in {"COMPLETED", "FAILED"}:
                if remote_status == "COMPLETED":
                    job.completed_at = datetime.now(timezone.utc)
                    db.commit()
                    self._apply_cleanup_policy(db, record.id)
                    return {"success": True, "job_id": job.id}

                error = status.get("error_message", "Remote training failed")
                self._fail(db, job, error)
                self._apply_cleanup_policy(db, record.id)
                return {"success": False, "error": error}

            time.sleep(poll_seconds)

        self._fail(db, job, "Training timed out after 24 hours.")
        self._apply_cleanup_policy(db, record.id)
        return {"success": False, "error": "Training timed out"}

    def _apply_cleanup_policy(self, db: Session, record_id: str) -> None:
        """Release GPU per training_cleanup_policy: KEEP, STOP, or DESTROY."""
        settings = get_settings()
        policy = (settings.training_cleanup_policy or "KEEP").upper()
        record = db.get(GpuInstanceRecord, record_id)
        if record is None or record.status in {
            GpuInstanceStatus.TERMINATED,
            GpuInstanceStatus.FAILED,
        }:
            return

        record.training_job_id = None
        if policy == "DESTROY":
            try:
                self._manager.delete(db, record_id, destroy_reason="training_complete")
            except Exception:
                logger.exception("Failed to destroy GPU %s after training", record_id)
            return
        if policy == "STOP":
            try:
                self._manager.stop(db, record_id)
            except Exception:
                logger.exception("Failed to stop GPU %s after training", record_id)
                record.status = GpuInstanceStatus.READY
                db.commit()
            return

        record.status = GpuInstanceStatus.READY
        db.commit()

    def _release_gpu(self, db: Session, record_id: str) -> None:
        """Backward-compatible alias — default KEEP policy."""
        self._apply_cleanup_policy(db, record_id)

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
        job.failure_reason = message
        job.last_error = message
        job.completed_at = datetime.now(timezone.utc)
        self._append_log(job, f"FAILED: {message}")
        db.commit()
        try:
            from backend.services.training_lock import get_training_lock

            get_training_lock().release(job.id)
        except Exception:
            pass
        return {"success": False, "error": message}
