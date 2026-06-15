"""End-to-end training job pipeline tests."""

from __future__ import annotations

import json

from sqlalchemy import select

from backend.models.model_registry import ModelRegistry, ModelRegistryStatus
from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.training_pipeline import TrainingPipelineService
from backend.services.training_monitor import TrainingMonitorService
from tests.conftest import make_ready_dataset_with_record


def test_successful_training_pipeline(db_session, training_env, monkeypatch):
    monkeypatch.setattr(
        "backend.workers.training_tasks.start_training_job.delay",
        lambda job_db_id: None,
    )

    make_ready_dataset_with_record(db_session, training_env, kaithi_text="x", hindi_text="एक")
    make_ready_dataset_with_record(db_session, training_env, kaithi_text="y", hindi_text="दो")

    monitor = TrainingMonitorService()
    created = monitor.check_training_condition(db_session)
    assert created["job_created"] is True

    result = TrainingPipelineService().run(db_session, created["job_id"])
    assert result["success"] is True

    job = db_session.get(TrainingJob, created["job_id"])
    assert job.status == TrainingJobStatus.COMPLETED
    assert job.progress == 100.0
    assert job.accuracy_score is not None
    assert job.output_model_path is not None

    registry = db_session.scalar(
        select(ModelRegistry).where(ModelRegistry.training_job_id == job.id)
    )
    assert registry is not None
    assert registry.status == ModelRegistryStatus.PRODUCTION


def test_failed_training_recovery(db_session, training_env):
    job = TrainingJob(
        job_id="training_job_fail",
        dataset_count=1,
        dataset_version="fail-v1",
        status=TrainingJobStatus.CREATED,
        model_version="1.0.0",
        dataset_ids_json=json.dumps(["missing-id"]),
    )
    db_session.add(job)
    db_session.commit()

    failed = TrainingPipelineService().run(db_session, job.id)
    assert failed["success"] is False

    db_session.refresh(job)
    assert job.status == TrainingJobStatus.FAILED
    assert job.error_message

    first = make_ready_dataset_with_record(db_session, training_env, kaithi_text="x", hindi_text="एक")
    second = make_ready_dataset_with_record(db_session, training_env, kaithi_text="y", hindi_text="दो")
    job.status = TrainingJobStatus.CREATED
    job.dataset_ids_json = json.dumps([first.id, second.id])
    job.error_message = None
    job.progress = 0.0
    db_session.commit()

    recovered = TrainingPipelineService().run(db_session, job.id)
    assert recovered["success"] is True
    db_session.refresh(job)
    assert job.status == TrainingJobStatus.COMPLETED
