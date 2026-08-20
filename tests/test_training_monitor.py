"""Training monitor tests — automatic training is disabled."""

from __future__ import annotations

from backend.services.training_monitor import TrainingMonitorService
from tests.conftest import make_ready_dataset_with_record


def test_threshold_not_reached(db_session, training_env):
    make_ready_dataset_with_record(db_session, training_env)

    monitor = TrainingMonitorService()
    result = monitor.check_training_condition(db_session)

    assert result["job_created"] is False
    assert result["threshold_met"] is False
    assert result["eligible_datasets"] == 1
    assert result.get("auto_training_disabled") is True


def test_threshold_reached_does_not_auto_create(db_session, training_env):
    """Even when threshold is met, monitor must not create jobs."""
    make_ready_dataset_with_record(db_session, training_env, kaithi_text="a", hindi_text="अ")
    make_ready_dataset_with_record(db_session, training_env, kaithi_text="b", hindi_text="ब")

    monitor = TrainingMonitorService()
    result = monitor.check_training_condition(db_session)

    assert result["job_created"] is False
    assert result["job_id"] is None
    assert result["threshold_met"] is True


def test_evaluate_hook_returns_none(db_session, training_env):
    make_ready_dataset_with_record(db_session, training_env, kaithi_text="a", hindi_text="अ")
    make_ready_dataset_with_record(db_session, training_env, kaithi_text="b", hindi_text="ब")

    assert TrainingMonitorService().evaluate(db_session) is None
