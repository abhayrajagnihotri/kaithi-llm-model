"""GPU fine-tuning pipeline — manual admin-triggered training only.

Flow:
    CREATED (queued)
        → DATASET_PREPARATION  (download dataset version from Spaces)
        → LOADING_MODEL        (load tokenizer + base model + LoRA)
        → TRAINING_RUNNING     (LoRA/QLoRA fine-tuning)
        → COMPLETED            (upload checkpoint to Spaces, register as TRAINED)

Evaluation is admin-triggered separately via POST /api/evaluation/start.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from backend.config.training import FineTuneConfig, get_training_config
from backend.models.dataset_version import DatasetVersion
from backend.models.model_registry import ModelRegistryStatus
from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.gpu_environment import detect_gpu
from backend.services.lora_trainer import LoRATrainer
from backend.services.model_registry_service import ModelRegistryService
from backend.services.storage import FOLDER_MODELS, StorageError, get_storage_service, upload_directory
from backend.services.training_checkpoint_service import TrainingCheckpointService
from backend.services.training_dataset_validator import (
    TrainingDatasetValidationError,
    validate_training_splits,
)
from backend.services.training_lock import get_training_lock

logger = logging.getLogger(__name__)


class GpuTrainingPipelineService:
    def __init__(self) -> None:
        self._trainer = LoRATrainer()
        self._registry = ModelRegistryService()
        self._checkpoints = TrainingCheckpointService()

    def run(self, db: Session, job_db_id: str) -> dict:
        config = get_training_config()
        job = db.get(TrainingJob, job_db_id)
        if job is None:
            return {"success": False, "error": "Training job not found"}

        if job.status not in {TrainingJobStatus.CREATED, TrainingJobStatus.FAILED}:
            return {"success": False, "error": f"Job not startable from status {job.status}"}

        if not get_training_lock().acquire(job.id):
            return {"success": False, "error": "Training lock already held"}

        fine_tune = self._resolve_config(job)
        gpu_info = detect_gpu(simulation_mode=config.simulation_mode)
        work_dir = self._resolve_workspace(job)
        cleanup_work_dir = work_dir is None
        if work_dir is None:
            work_dir = Path(tempfile.mkdtemp(prefix=f"kaithi-train-{job.job_id}-"))
        dataset_dir = work_dir / "dataset"
        dataset_dir.mkdir(parents=True, exist_ok=True)

        try:
            self._append_log(job, "GPU training pipeline started (admin-triggered).")
            self._append_log(job, f"GPU: {json.dumps(gpu_info.to_dict())}")
            self._set_status(job, TrainingJobStatus.DATASET_PREPARATION, 5.0)
            db.commit()

            version = self._load_dataset_version(db, job)
            train_path, val_path = self._download_splits(version, dataset_dir)
            try:
                validate_training_splits(train_path, val_path)
            except TrainingDatasetValidationError as exc:
                return self._fail(db, job, str(exc), permanent=True)

            job.dataset_snapshot_path = str(dataset_dir)
            self._append_log(
                job,
                f"Dataset downloaded: train={train_path.name}, val={val_path.name}",
            )

            if not config.simulation_mode and not gpu_info.available:
                return self._fail(db, job, "GPU unavailable and simulation mode disabled.")

            self._set_status(job, TrainingJobStatus.LOADING_MODEL, 15.0)
            self._append_log(
                job,
                f"Loading base model {fine_tune.base_model} with LoRA rank={fine_tune.lora_rank}",
            )
            db.commit()

            model_output = self._resolve_model_output(job, config.training_output_root)
            model_name = job.model_name or config.model_name

            def on_progress(step: int, total: int, message: str) -> None:
                job.current_step = step
                job.total_steps = total
                pct = 20.0 + (50.0 * step / max(total, 1))
                job.progress = min(pct, 70.0)
                self._append_log(job, message)
                if fine_tune.checkpoint_frequency > 0 and step % fine_tune.checkpoint_frequency == 0:
                    self._maybe_record_checkpoint(
                        db,
                        job=job,
                        model_name=model_name,
                        local_dir=model_output,
                        step=step,
                        total=total,
                    )
                db.commit()

            self._set_status(job, TrainingJobStatus.TRAINING_RUNNING, 20.0)
            db.commit()

            train_result = self._trainer.train(
                train_path=str(train_path),
                validation_path=str(val_path),
                output_path=str(model_output),
                config=fine_tune,
                model_name=model_name,
                simulation_mode=config.simulation_mode,
                on_progress=on_progress,
            )
            if not train_result.success:
                return self._fail(db, job, train_result.error or "LoRA training failed.")

            job.total_steps = train_result.total_steps
            self._append_log(job, train_result.logs)
            db.commit()

            self._set_status(job, TrainingJobStatus.UPLOADING_MODEL, 85.0)
            self._append_log(job, "Uploading model artifacts to storage.")
            db.commit()

            storage_path = self._upload_checkpoint(
                checkpoint_dir=Path(train_result.output_path),
                model_name=model_name,
                version=job.model_version,
            )
            job.checkpoint_path = storage_path
            job.output_model_path = storage_path
            self._append_log(job, f"Checkpoint uploaded to {storage_path}")

            self._registry.register_from_job(
                db,
                job,
                model_name=model_name,
                promote_to_production=False,
                status=ModelRegistryStatus.TRAINED,
                base_model=fine_tune.base_model,
                gpu_used=train_result.device if hasattr(train_result, "device") else None,
            )

            self._set_status(job, TrainingJobStatus.COMPLETED, 100.0)
            job.completed_at = datetime.now(timezone.utc)
            self._append_log(
                job,
                "Training completed. Model registered as TRAINED — run admin evaluation separately.",
            )
            db.commit()
            get_training_lock().release(job.id)

            return {
                "success": True,
                "job_id": job.id,
                "public_job_id": job.job_id,
                "checkpoint_path": storage_path,
                "accuracy_score": job.accuracy_score,
            }
        except Exception as exc:
            logger.exception("GPU training pipeline failed for %s", job_db_id)
            db.rollback()
            job = db.get(TrainingJob, job_db_id)
            if job:
                return self._fail(db, job, str(exc))
            raise
        finally:
            if cleanup_work_dir:
                shutil.rmtree(work_dir, ignore_errors=True)

    # ----------------------------------------------------------------- helpers

    @staticmethod
    def _resolve_workspace(job: TrainingJob) -> Path | None:
        workspace = os.environ.get("TRAINING_WORKSPACE")
        if workspace:
            root = Path(workspace)
            root.mkdir(parents=True, exist_ok=True)
            return root
        dataset_root = os.environ.get("DATASET_PATH")
        if dataset_root:
            return Path(dataset_root).parent
        return None

    @staticmethod
    def _resolve_model_output(job: TrainingJob, default_root: str) -> Path:
        output_root = os.environ.get("MODEL_OUTPUT_PATH")
        if output_root:
            out = Path(output_root) / job.job_id / "checkpoint"
        else:
            out = Path(default_root) / job.job_id / "checkpoint"
        out.mkdir(parents=True, exist_ok=True)
        return out

    def _maybe_record_checkpoint(
        self,
        db: Session,
        *,
        job: TrainingJob,
        model_name: str,
        local_dir: Path,
        step: int,
        total: int,
    ) -> None:
        if not local_dir.exists():
            return
        checkpoint_name = f"checkpoint_{step:03d}"
        storage_prefix = (
            f"{FOLDER_MODELS}/{model_name}/{job.model_version}/checkpoints/{checkpoint_name}"
        )
        try:
            storage_path = upload_directory(local_dir, storage_prefix)
        except StorageError as exc:
            self._append_log(job, f"Checkpoint upload skipped at step {step}: {exc}")
            return

        self._checkpoints.record(
            db,
            training_job_id=job.id,
            path=storage_path,
            step=step,
            epoch=job.current_epoch,
            loss=job.current_loss,
        )
        job.checkpoint_path = storage_path
        self._append_log(job, f"Checkpoint saved at step {step}/{total}: {storage_path}")

    @staticmethod
    def _resolve_config(job: TrainingJob) -> FineTuneConfig:
        if job.training_config_json:
            try:
                return FineTuneConfig.from_dict(json.loads(job.training_config_json))
            except (json.JSONDecodeError, TypeError):
                pass
        return get_training_config().fine_tune_defaults

    @staticmethod
    def _load_dataset_version(db: Session, job: TrainingJob) -> DatasetVersion:
        if not job.dataset_version_id:
            raise RuntimeError("Job has no dataset_version_id — cannot load dataset.")
        version = db.get(DatasetVersion, job.dataset_version_id)
        if version is None:
            raise RuntimeError(f"Dataset version not found for job {job.job_id}.")
        if not version.train_path or not version.validation_path:
            raise RuntimeError(
                f"Dataset version '{version.version}' is missing train/validation paths."
            )
        return version

    @staticmethod
    def _download_splits(version: DatasetVersion, work_dir: Path) -> tuple[Path, Path]:
        storage = get_storage_service()
        train_local = work_dir / "train.jsonl"
        val_local = work_dir / "validation.jsonl"
        try:
            train_local.write_bytes(storage.download(version.train_path))
            val_local.write_bytes(storage.download(version.validation_path))
        except StorageError as exc:
            raise RuntimeError(f"Failed to download dataset splits: {exc}") from exc
        return train_local, val_local

    @staticmethod
    def _upload_checkpoint(*, checkpoint_dir: Path, model_name: str, version: str) -> str:
        storage_prefix = f"{FOLDER_MODELS}/{model_name}/{version}"
        if not any(checkpoint_dir.rglob("*")):
            raise RuntimeError("No checkpoint files to upload.")
        return upload_directory(checkpoint_dir, storage_prefix)

    @staticmethod
    def _append_log(job: TrainingJob, message: str) -> None:
        timestamp = datetime.now(timezone.utc).isoformat()
        entry = f"[{timestamp}] {message}"
        job.training_logs = f"{job.training_logs}\n{entry}" if job.training_logs else entry

    @staticmethod
    def _set_status(job: TrainingJob, status: TrainingJobStatus, progress: float) -> None:
        job.status = status
        job.progress = progress
        if job.started_at is None:
            job.started_at = datetime.now(timezone.utc)

    @staticmethod
    def _fail(
        db: Session,
        job: TrainingJob,
        error: str,
        *,
        permanent: bool = False,
    ) -> dict:
        from backend.services.training_retry import is_retryable_training_failure

        GpuTrainingPipelineService._append_log(job, f"FAILED: {error}")
        job.status = TrainingJobStatus.FAILED
        job.error_message = error
        job.failure_reason = error
        job.last_error = error
        if not permanent and is_retryable_training_failure(error):
            job.retry_count = (job.retry_count or 0) + 1
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        get_training_lock().release(job.id)
        return {"success": False, "job_id": job.id, "error": error, "retryable": not permanent}
