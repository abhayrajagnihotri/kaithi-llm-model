"""Training pipeline orchestration — dataset prep through model registration."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from backend.config.training import get_training_config
from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.model_evaluator import ModelEvaluator
from backend.services.model_registry_service import ModelRegistryService
from backend.services.model_service import ModelService
from backend.services.model_trainer import get_model_trainer, gpu_available
from backend.services.training_dataset_builder import TrainingDatasetBuilder
from backend.services.training_lock import get_training_lock

logger = logging.getLogger(__name__)


class TrainingPipelineService:
    def __init__(self) -> None:
        self._builder = TrainingDatasetBuilder()
        self._evaluator = ModelEvaluator()
        self._registry = ModelRegistryService()
        self._model_service = ModelService()

    def run(self, db: Session, job_db_id: str) -> dict:
        config = get_training_config()
        job = db.get(TrainingJob, job_db_id)
        if job is None:
            return {"success": False, "error": "Training job not found"}

        if job.status not in {TrainingJobStatus.CREATED, TrainingJobStatus.FAILED}:
            return {"success": False, "error": f"Job not startable from status {job.status}"}

        if not get_training_lock().acquire(job.id):
            return {"success": False, "error": "Training lock already held"}

        try:
            self._append_log(job, "Training pipeline started.")
            self._set_status(job, TrainingJobStatus.DATASET_PREPARATION, 15.0)
            db.commit()

            if not config.simulation_mode and not gpu_available():
                return self._fail(db, job, "GPU unavailable and simulation mode disabled.")

            built = self._builder.build_for_job(db, job)
            self._append_log(
                job,
                f"Dataset prepared: train={built.train_count}, val={built.validation_count}",
            )
            self._set_status(job, TrainingJobStatus.TRAINING_RUNNING, 40.0)
            db.commit()

            from pathlib import Path

            model_output = Path(config.training_output_root) / job.job_id / "model"
            trainer = get_model_trainer()
            train_result = trainer.train_model(
                dataset_path=str(built.dataset_dir),
                model_name=config.model_name,
                output_path=str(model_output),
            )
            if not train_result.success:
                return self._fail(db, job, train_result.error or "Model training failed.")

            job.output_model_path = train_result.output_path
            self._append_log(job, train_result.logs)
            self._set_status(job, TrainingJobStatus.EVALUATION, 80.0)
            db.commit()

            evaluation = self._evaluator.evaluate(
                validation_path=str(built.validation_path),
                output_dir=str(Path(config.training_output_root) / job.job_id / "evaluation"),
                model_output_path=train_result.output_path,
            )
            job.accuracy_score = evaluation.accuracy_score
            job.evaluation_report_path = evaluation.report_path
            self._append_log(
                job,
                f"Evaluation complete — accuracy={evaluation.accuracy_score}, "
                f"CER={evaluation.cer}, WER={evaluation.wer}",
            )

            candidate = self._registry.register_from_job(
                db,
                job,
                model_name=config.model_name,
                promote_to_production=False,
            )
            deployed = self._model_service.deploy_if_better(db, candidate)
            self._append_log(
                job,
                "Model deployed to production."
                if deployed
                else "Model registered in staging — production accuracy is higher.",
            )

            self._set_status(job, TrainingJobStatus.COMPLETED, 100.0)
            job.completed_at = datetime.now(timezone.utc)
            self._append_log(job, "Training job completed successfully.")
            db.commit()
            get_training_lock().release(job.id)

            return {
                "success": True,
                "job_id": job.id,
                "public_job_id": job.job_id,
                "accuracy_score": job.accuracy_score,
                "model_path": job.output_model_path,
            }
        except Exception as exc:
            logger.exception("Training pipeline failed for %s", job_db_id)
            db.rollback()
            job = db.get(TrainingJob, job_db_id)
            if job:
                return self._fail(db, job, str(exc))
            raise

    @staticmethod
    def _append_log(job: TrainingJob, message: str) -> None:
        timestamp = datetime.now(timezone.utc).isoformat()
        entry = f"[{timestamp}] {message}"
        job.training_logs = f"{job.training_logs}\n{entry}" if job.training_logs else entry

    @staticmethod
    def _set_status(job: TrainingJob, status: TrainingJobStatus, progress: float) -> None:
        job.status = status
        job.progress = progress

    @staticmethod
    def _fail(db: Session, job: TrainingJob, error: str) -> dict:
        TrainingPipelineService._append_log(job, f"FAILED: {error}")
        job.status = TrainingJobStatus.FAILED
        job.error_message = error
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        get_training_lock().release(job.id)
        return {"success": False, "job_id": job.id, "error": error}
