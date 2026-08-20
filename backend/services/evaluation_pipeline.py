"""Admin-triggered model evaluation pipeline.

Flow:
    queued
        → running          (load checkpoint + test dataset)
        → completed        (metrics saved, model status updated)
    or failed
"""

from __future__ import annotations

import json
import logging
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from backend.config.settings import get_settings
from backend.config.training import get_training_config
from backend.models.dataset_version import DatasetVersion
from backend.models.evaluation_job import EvaluationJob, EvaluationJobStatus, EvaluationReportStatus
from backend.models.model_registry import ModelRegistry, ModelRegistryStatus
from backend.services.model_evaluator import ModelEvaluator
from backend.services.storage import FOLDER_MODELS, StorageError, get_storage_service, upload_file

logger = logging.getLogger(__name__)

FOLDER_EVALUATION_REPORTS = f"{FOLDER_MODELS}/evaluation-reports"


class EvaluationPipelineService:
    def __init__(self) -> None:
        self._evaluator = ModelEvaluator()

    def run(self, db: Session, job_db_id: str) -> dict:
        settings = get_settings()
        training_config = get_training_config()
        job = db.get(EvaluationJob, job_db_id)
        if job is None:
            return {"success": False, "error": "Evaluation job not found."}

        if job.status not in {EvaluationJobStatus.QUEUED, EvaluationJobStatus.FAILED}:
            return {"success": False, "error": f"Job not startable from status {job.status.value}."}

        model = db.get(ModelRegistry, job.model_id)
        if model is None:
            return self._fail(db, job, "Linked model not found.")

        if not model.path:
            return self._fail(db, job, "Model checkpoint is not available.")

        dataset = self._load_dataset_version(db, job)
        if dataset is None:
            return self._fail(db, job, "Evaluation dataset version not found.")

        dataset_path = dataset.test_path or dataset.validation_path
        if not dataset_path:
            return self._fail(db, job, "Evaluation dataset has no test or validation split.")

        work_dir = Path(tempfile.mkdtemp(prefix=f"kaithi-eval-{job.evaluation_id}-"))
        try:
            self._set_status(job, EvaluationJobStatus.RUNNING, 10.0)
            model.status = ModelRegistryStatus.EVALUATION_RUNNING
            job.started_at = datetime.now(timezone.utc)
            db.commit()

            local_dataset = work_dir / "evaluation.jsonl"
            try:
                local_dataset.write_bytes(get_storage_service().download(dataset_path))
            except StorageError as exc:
                return self._fail(db, job, f"Failed to download evaluation dataset: {exc}")

            job.progress = 40.0
            db.commit()

            evaluation = self._evaluator.evaluate(
                dataset_path=str(local_dataset),
                output_dir=str(work_dir / "report"),
                model_output_path=model.path,
                simulation_mode=training_config.simulation_mode,
            )

            job.progress = 75.0
            db.commit()

            report_bytes = Path(evaluation.report_path).read_bytes()
            report_storage_path = (
                f"{FOLDER_EVALUATION_REPORTS}/{job.evaluation_id}/evaluation_report.json"
            )
            try:
                upload_file(
                    data=report_bytes,
                    filename="evaluation_report.json",
                    content_type="application/json",
                    folder=f"{FOLDER_EVALUATION_REPORTS}/{job.evaluation_id}",
                )
            except StorageError as exc:
                return self._fail(db, job, f"Failed to upload evaluation report: {exc}")

            threshold = settings.min_validation_score
            passed = evaluation.accuracy_score >= threshold
            report_status = (
                EvaluationReportStatus.PASSED if passed else EvaluationReportStatus.NEEDS_REVIEW
            )
            model_status = (
                ModelRegistryStatus.EVALUATION_COMPLETED
                if passed
                else ModelRegistryStatus.NEEDS_REVIEW
            )

            metrics_payload = {
                "model": job.model_version,
                "dataset": job.evaluation_dataset,
                "accuracy": evaluation.accuracy_score,
                "character_accuracy": evaluation.character_accuracy,
                "exact_match_accuracy": evaluation.exact_match_accuracy,
                "bleu_score": evaluation.bleu_score,
                "samples": evaluation.total_samples,
                "failed_samples": evaluation.failed_samples,
                "status": report_status.value,
                "cer": round(evaluation.cer, 4),
                "wer": round(evaluation.wer, 4),
            }

            job.metrics_json = json.dumps(metrics_payload, ensure_ascii=False)
            job.report_path = report_storage_path
            job.report_status = report_status
            job.progress = 100.0
            job.status = EvaluationJobStatus.COMPLETED
            job.completed_at = datetime.now(timezone.utc)

            model.accuracy = evaluation.accuracy_score
            model.evaluation_report_path = report_storage_path
            model.status = model_status
            model.updated_at = datetime.now(timezone.utc)
            db.commit()

            logger.info(
                "Evaluation %s completed — accuracy=%.2f status=%s",
                job.evaluation_id,
                evaluation.accuracy_score,
                model_status.value,
            )
            return {
                "success": True,
                "evaluation_id": job.evaluation_id,
                "status": job.status.value,
                "report": metrics_payload,
            }
        except Exception as exc:
            logger.exception("Evaluation pipeline failed for %s", job_db_id)
            db.rollback()
            job = db.get(EvaluationJob, job_db_id)
            model = db.get(ModelRegistry, job.model_id) if job else None
            if job:
                self._fail(db, job, str(exc), model=model)
            return {"success": False, "error": str(exc)}
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

    @staticmethod
    def _load_dataset_version(db: Session, job: EvaluationJob) -> DatasetVersion | None:
        if job.dataset_version_id:
            version = db.get(DatasetVersion, job.dataset_version_id)
            if version:
                return version
        from sqlalchemy import select

        return db.scalar(
            select(DatasetVersion).where(DatasetVersion.version == job.evaluation_dataset)
        )

    @staticmethod
    def _set_status(job: EvaluationJob, status: EvaluationJobStatus, progress: float) -> None:
        job.status = status
        job.progress = progress

    @staticmethod
    def _fail(
        db: Session,
        job: EvaluationJob,
        error: str,
        *,
        model: ModelRegistry | None = None,
    ) -> dict:
        job.status = EvaluationJobStatus.FAILED
        job.error_message = error
        job.completed_at = datetime.now(timezone.utc)
        if model and model.status == ModelRegistryStatus.EVALUATION_RUNNING:
            model.status = (
                ModelRegistryStatus.EVALUATION_PENDING
                if model.evaluation_report_path is None
                else ModelRegistryStatus.EVALUATION_COMPLETED
            )
            model.updated_at = datetime.now(timezone.utc)
        db.commit()
        return {"success": False, "evaluation_id": job.evaluation_id, "error": error}
