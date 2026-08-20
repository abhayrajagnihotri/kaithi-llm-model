"""End-to-end GPU training pipeline tests (simulation mode)."""

from __future__ import annotations

from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.dataset_version_service import DatasetVersionService
from backend.services.gpu_training_pipeline import GpuTrainingPipelineService
from backend.services.training_job_service import TrainingJobService
from tests.conftest import make_ready_dataset_with_record


def test_successful_gpu_training_pipeline(db_session, training_env, monkeypatch):
    monkeypatch.setattr(
        "backend.workers.gpu_training_tasks.run_gpu_training_job.delay",
        lambda job_id: None,
    )

    make_ready_dataset_with_record(db_session, training_env, kaithi_text="x", hindi_text="एक")
    make_ready_dataset_with_record(db_session, training_env, kaithi_text="y", hindi_text="दो")

    version = DatasetVersionService(db_session).create_version(name="train-set")
    DatasetVersionService(db_session).mark_ready(version.id)

    job = TrainingJobService().start_training(
        db_session,
        model_name="kaithi-llm-v1",
        dataset_version=version.version,
        dispatch=False,
    )

    result = GpuTrainingPipelineService().run(db_session, job.id)
    assert result["success"] is True

    refreshed = db_session.get(TrainingJob, job.id)
    assert refreshed.status == TrainingJobStatus.COMPLETED
    assert refreshed.progress == 100.0
    assert refreshed.checkpoint_path is not None


def test_failed_training_recovery(db_session, training_env, monkeypatch):
    monkeypatch.setattr(
        "backend.workers.gpu_training_tasks.run_gpu_training_job.delay",
        lambda job_id: None,
    )

    job = TrainingJob(
        job_id="training_job_fail",
        dataset_count=1,
        dataset_version="missing-v1",
        status=TrainingJobStatus.CREATED,
        model_version="1.0.0",
        model_name="kaithi-llm-v1",
    )
    db_session.add(job)
    db_session.commit()

    failed = GpuTrainingPipelineService().run(db_session, job.id)
    assert failed["success"] is False

    db_session.refresh(job)
    assert job.status == TrainingJobStatus.FAILED
    assert job.error_message
