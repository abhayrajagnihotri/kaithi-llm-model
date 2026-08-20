"""Tests for manual GPU training trigger (STEP 13)."""

from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.models.database import get_db
from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.dataset_version_service import DatasetVersionService
from backend.services.gpu_training_pipeline import GpuTrainingPipelineService
from backend.services.training_job_service import TrainingJobError, TrainingJobService
from backend.services.training_monitor import TrainingMonitorService
from tests.conftest import make_ready_dataset_with_record


@pytest.fixture
def gpu_training_app(db_session, temp_storage_root):
    from backend.api.dataset_versions import router as dataset_versions_router
    from backend.api.training import router as training_router

    def override_db():
        yield db_session

    app = FastAPI()
    app.include_router(dataset_versions_router, prefix="/api")
    app.include_router(training_router, prefix="/api")
    app.dependency_overrides[get_db] = override_db
    return app


@pytest.fixture
def admin_gpu_client(gpu_training_app, admin_token):
    client = TestClient(gpu_training_app)
    client.cookies.set("kaithi_session", admin_token)
    return client


def _ready_version(db_session, temp_storage_root):
    make_ready_dataset_with_record(db_session, temp_storage_root, kaithi_text="x", hindi_text="एक")
    make_ready_dataset_with_record(db_session, temp_storage_root, kaithi_text="y", hindi_text="दो")
    service = DatasetVersionService(db_session)
    version = service.create_version(name="Kaithi Hindi Dataset")
    return service.mark_ready(version.id)


def test_monitor_never_auto_creates_jobs(db_session, training_env, monkeypatch):
    monkeypatch.setenv("TRAINING_ENABLED", "true")
    make_ready_dataset_with_record(db_session, training_env, kaithi_text="a", hindi_text="अ")
    make_ready_dataset_with_record(db_session, training_env, kaithi_text="b", hindi_text="ब")

    result = TrainingMonitorService().check_training_condition(db_session)
    assert result["job_created"] is False
    assert result.get("auto_training_disabled") is True


def test_manual_start_dispatches_gpu_task(db_session, temp_storage_root, monkeypatch):
    dispatched: list[str] = []

    monkeypatch.setattr(
        "backend.workers.gpu_training_tasks.run_gpu_training_job.delay",
        lambda job_id: dispatched.append(job_id),
    )

    version = _ready_version(db_session, temp_storage_root)
    job = TrainingJobService().start_training(
        db_session,
        model_name="kaithi-llm-v1",
        dataset_version=version.version,
        training_config={"epochs": 2, "lora_rank": 4},
        created_by="admin-1",
    )

    assert job.status == TrainingJobStatus.CREATED
    assert job.training_config_json
    config = json.loads(job.training_config_json)
    assert config["epochs"] == 2
    assert config["lora_rank"] == 4
    assert len(dispatched) == 1
    assert dispatched[0] == job.id


def test_manual_start_rejects_draft_version(db_session, temp_storage_root):
    make_ready_dataset_with_record(db_session, temp_storage_root, kaithi_text="x", hindi_text="एक")
    make_ready_dataset_with_record(db_session, temp_storage_root, kaithi_text="y", hindi_text="दो")
    draft = DatasetVersionService(db_session).create_version(name="draft")

    with pytest.raises(TrainingJobError):
        TrainingJobService().start_training(
            db_session,
            model_name="kaithi-llm-v1",
            dataset_version=draft.version,
        )


def test_gpu_pipeline_simulation_completes(db_session, temp_storage_root, training_env, monkeypatch):
    monkeypatch.setattr(
        "backend.workers.gpu_training_tasks.run_gpu_training_job.delay",
        lambda job_id: None,
    )

    version = _ready_version(db_session, temp_storage_root)
    job = TrainingJobService().start_training(
        db_session,
        model_name="kaithi-llm-v1",
        dataset_version=version.version,
        dispatch=False,
    )

    result = GpuTrainingPipelineService().run(db_session, job.id)
    assert result["success"] is True

    db_session.refresh(job)
    refreshed = db_session.get(TrainingJob, job.id)
    assert refreshed.status == TrainingJobStatus.COMPLETED
    assert refreshed.progress == 100.0
    assert refreshed.checkpoint_path
    assert refreshed.checkpoint_path.startswith("kaithi-models/")


def test_training_start_api(admin_gpu_client, db_session, temp_storage_root, monkeypatch):
    monkeypatch.setattr(
        "backend.workers.gpu_training_tasks.run_gpu_training_job.delay",
        lambda job_id: None,
    )
    version = _ready_version(db_session, temp_storage_root)

    response = admin_gpu_client.post(
        "/api/training/start",
        json={
            "model_name": "kaithi-llm-v1",
            "dataset_version": version.version,
            "training_config": {"epochs": 3, "learning_rate": 0.0002, "lora_rank": 8},
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "CREATED"
    assert body["job_id"].startswith("training_job_")


def test_no_job_without_admin_click_means_idle_worker(db_session, temp_storage_root):
    """Scenario 1: no CREATED jobs → worker has nothing to run."""
    _ready_version(db_session, temp_storage_root)
    from sqlalchemy import select

    queued = db_session.scalar(
        select(TrainingJob).where(TrainingJob.status == TrainingJobStatus.CREATED)
    )
    assert queued is None
