"""Tests for Phase 4 training orchestration."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from backend.services.training_dataset_validator import (
    TrainingDatasetValidationError,
    validate_jsonl_file,
)
from backend.services.training_preflight import training_display_status
from backend.services.training_retry import (
    is_permanent_training_failure,
    is_retryable_training_failure,
)


def test_validate_jsonl_requires_kaithi_and_hindi(tmp_path: Path) -> None:
    path = tmp_path / "train.jsonl"
    path.write_text(
        json.dumps({"kaithi_text": "abc", "hindi_text": "xyz"}) + "\n",
        encoding="utf-8",
    )
    stats = validate_jsonl_file(path)
    assert stats["rows"] == 1


def test_validate_jsonl_missing_field(tmp_path: Path) -> None:
    path = tmp_path / "train.jsonl"
    path.write_text(json.dumps({"kaithi_text": "abc"}) + "\n", encoding="utf-8")
    with pytest.raises(TrainingDatasetValidationError, match="hindi_text"):
        validate_jsonl_file(path)


def test_training_display_status_mapping() -> None:
    assert training_display_status("CREATED") == "QUEUED"
    assert training_display_status("DATASET_PREPARATION") == "PREPARING_DATA"
    assert training_display_status("TRAINING_RUNNING") == "TRAINING"
    assert training_display_status("EVALUATION") == "VALIDATING"


def test_retry_policy() -> None:
    assert is_permanent_training_failure("Dataset missing required kaithi_text field")
    assert not is_retryable_training_failure("Dataset missing required kaithi_text field")
    assert is_retryable_training_failure("Failed to download dataset splits: network timeout")


def test_training_preflight_rejects_unready_gpu(db_session) -> None:
    from backend.models.dataset_version import DatasetVersion, DatasetVersionStatus
    from backend.models.gpu_instance import (
        GpuBootstrapStatus,
        GpuInstanceRecord,
        GpuInstanceStatus,
        GpuPurpose,
    )
    from backend.services.training_job_service import TrainingJobError
    from backend.services.training_preflight import TrainingPreflightService

    version = DatasetVersion(
        name="Test Version",
        version="v1",
        storage_path="datasets/v1",
        status=DatasetVersionStatus.READY,
        train_path="datasets/v1/train.jsonl",
        validation_path="datasets/v1/validation.jsonl",
        train_count=10,
    )
    db_session.add(version)
    db_session.flush()

    gpu = GpuInstanceRecord(
        provider="local",
        instance_id="local-1",
        gpu_type="H100",
        status=GpuInstanceStatus.READY,
        bootstrap_status=GpuBootstrapStatus.BOOTSTRAPPING,
        purpose=GpuPurpose.TRAINING,
    )
    db_session.add(gpu)
    db_session.commit()

    with patch("backend.services.training_preflight.check_storage_connection"):
        with pytest.raises(TrainingJobError, match="not ready for training"):
            TrainingPreflightService().validate_start(
                db_session,
                version=version,
                gpu_instance_id=gpu.id,
            )


def test_training_checkpoint_service(db_session) -> None:
    from backend.models.training_job import TrainingJob, TrainingJobStatus
    from backend.services.training_checkpoint_service import TrainingCheckpointService

    job = TrainingJob(
        job_id="training_job_001",
        dataset_count=1,
        dataset_version="v1",
        status=TrainingJobStatus.CREATED,
        model_version="1.0.0",
    )
    db_session.add(job)
    db_session.commit()

    svc = TrainingCheckpointService()
    row = svc.record(
        db_session,
        training_job_id=job.id,
        path="models/demo/checkpoint_001",
        step=100,
        epoch=1,
        loss=0.42,
    )
    assert row.step == 100
    listed = svc.list_for_job(db_session, job.id)
    assert len(listed) == 1
    assert listed[0]["path"].endswith("checkpoint_001")
