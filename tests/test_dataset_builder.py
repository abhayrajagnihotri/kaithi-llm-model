"""Training dataset builder tests."""

from __future__ import annotations

import json

from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.training_dataset_builder import TrainingDatasetBuilder
from tests.conftest import make_ready_dataset_with_record


def test_dataset_builder_creates_jsonl(db_session, training_env):
    first = make_ready_dataset_with_record(
        db_session, training_env, kaithi_text="kaithi-a", hindi_text="हिंदी-अ"
    )
    second = make_ready_dataset_with_record(
        db_session, training_env, kaithi_text="kaithi-b", hindi_text="हिंदी-ब"
    )

    job = TrainingJob(
        job_id="training_job_test",
        dataset_count=2,
        dataset_version="test-v1",
        status=TrainingJobStatus.CREATED,
        model_version="1.0.0",
        dataset_ids_json=json.dumps([first.id, second.id]),
    )
    db_session.add(job)
    db_session.commit()

    built = TrainingDatasetBuilder().build_for_job(db_session, job)

    assert built.train_path.is_file()
    assert built.validation_path.is_file()
    assert built.train_count >= 1
    assert built.validation_count >= 1

    sample = json.loads(built.train_path.read_text(encoding="utf-8").splitlines()[0])
    assert sample["instruction"]
    assert sample["input"]
    assert "output" in sample
