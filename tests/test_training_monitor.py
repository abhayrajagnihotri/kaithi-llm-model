"""Training monitor tests."""

from __future__ import annotations

from backend.models.dataset import DatasetStatus
from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.training_monitor import TrainingMonitorService
from tests.conftest import make_ready_dataset_with_record


def test_threshold_not_reached(db_session, training_env):
    make_ready_dataset_with_record(db_session, training_env)

    monitor = TrainingMonitorService()
    result = monitor.check_training_condition(db_session)

    assert result["job_created"] is False
    assert result["threshold_met"] is False
    assert result["eligible_datasets"] == 1


def test_threshold_reached_creates_job(db_session, training_env, monkeypatch):
    monkeypatch.setattr(
        "backend.workers.training_tasks.start_training_job.delay",
        lambda job_db_id: None,
    )

    make_ready_dataset_with_record(db_session, training_env, kaithi_text="a", hindi_text="अ")
    make_ready_dataset_with_record(db_session, training_env, kaithi_text="b", hindi_text="ब")

    monitor = TrainingMonitorService()
    result = monitor.check_training_condition(db_session)

    assert result["job_created"] is True
    assert result["job_id"] is not None

    job = db_session.get(TrainingJob, result["job_id"])
    assert job is not None
    assert job.status == TrainingJobStatus.CREATED
    assert job.dataset_count == 2
    assert job.job_id.startswith("training_job_")


def test_duplicate_training_prevention(db_session, training_env, monkeypatch):
    monkeypatch.setattr(
        "backend.workers.training_tasks.start_training_job.delay",
        lambda job_db_id: None,
    )

    make_ready_dataset_with_record(db_session, training_env, kaithi_text="a", hindi_text="अ")
    make_ready_dataset_with_record(db_session, training_env, kaithi_text="b", hindi_text="ब")

    monitor = TrainingMonitorService()
    first = monitor.check_training_condition(db_session)
    assert first["job_created"] is True

    # Remaining datasets are USED_FOR_TRAINING — no new eligible set.
    second = monitor.check_training_condition(db_session)
    assert second["job_created"] is False
