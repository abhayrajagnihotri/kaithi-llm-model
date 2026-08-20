"""Tests for the training job management foundation (STEP 12)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.models.database import get_db
from backend.models.training_job import TrainingJobStatus
from backend.services.dataset_version_service import DatasetVersionService
from backend.services.training_job_service import TrainingJobError, TrainingJobService
from tests.conftest import make_ready_dataset_with_record


@pytest.fixture
def training_app(db_session, temp_storage_root):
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
def admin_training_client(training_app, admin_token):
    client = TestClient(training_app)
    client.cookies.set("kaithi_session", admin_token)
    return client


def _ready_version(db_session, temp_storage_root):
    make_ready_dataset_with_record(db_session, temp_storage_root, kaithi_text="x", hindi_text="एक")
    make_ready_dataset_with_record(db_session, temp_storage_root, kaithi_text="y", hindi_text="दो")
    service = DatasetVersionService(db_session)
    version = service.create_version(name="Kaithi Hindi Dataset")
    return service.mark_ready(version.id)


def test_create_job_requires_ready_version(db_session, temp_storage_root):
    make_ready_dataset_with_record(db_session, temp_storage_root, kaithi_text="x", hindi_text="एक")
    make_ready_dataset_with_record(db_session, temp_storage_root, kaithi_text="y", hindi_text="दो")
    draft = DatasetVersionService(db_session).create_version(name="draft only")

    service = TrainingJobService()
    with pytest.raises(TrainingJobError):
        service.create_job(
            db_session, model_name="kaithi-llm-v1", dataset_version=draft.version
        )


def test_create_and_advance_job(db_session, temp_storage_root):
    version = _ready_version(db_session, temp_storage_root)
    service = TrainingJobService()

    job = service.create_job(
        db_session, model_name="kaithi-llm-v1", dataset_version=version.version
    )
    assert job.status == TrainingJobStatus.CREATED
    assert job.progress == 0.0
    assert job.dataset_version_id == version.id
    assert job.model_name == "kaithi-llm-v1"

    updated = service.update_status(
        db_session, job.job_id, status="TRAINING_RUNNING", progress=42.0
    )
    assert updated.status == TrainingJobStatus.TRAINING_RUNNING
    assert updated.progress == 42.0
    assert updated.started_at is not None

    done = service.update_status(db_session, job.job_id, status="COMPLETED", progress=100.0)
    assert done.status == TrainingJobStatus.COMPLETED
    assert done.completed_at is not None

    with pytest.raises(TrainingJobError):
        service.update_status(db_session, job.job_id, status="TRAINING_RUNNING")


def test_cancel_job(db_session, temp_storage_root):
    version = _ready_version(db_session, temp_storage_root)
    service = TrainingJobService()
    job = service.create_job(db_session, model_name="m", dataset_version=version.version)

    cancelled = service.cancel_job(db_session, job.job_id)
    assert cancelled.status == TrainingJobStatus.CANCELLED

    with pytest.raises(TrainingJobError):
        service.cancel_job(db_session, job.job_id)


def test_invalid_status_value(db_session, temp_storage_root):
    version = _ready_version(db_session, temp_storage_root)
    service = TrainingJobService()
    job = service.create_job(db_session, model_name="m", dataset_version=version.version)
    with pytest.raises(TrainingJobError):
        service.update_status(db_session, job.job_id, status="NOT_A_STATUS")


def test_training_job_api_flow(admin_training_client, db_session, temp_storage_root):
    version = _ready_version(db_session, temp_storage_root)

    created = admin_training_client.post(
        "/api/training/jobs",
        json={"model_name": "kaithi-llm-v1", "dataset_version": version.version},
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["status"] == "CREATED"
    job_id = body["job_id"]

    listing = admin_training_client.get("/api/training/jobs")
    assert listing.status_code == 200
    assert len(listing.json()["jobs"]) == 1

    detail = admin_training_client.get(f"/api/training/jobs/{job_id}")
    assert detail.status_code == 200
    assert detail.json()["job"]["training_logs"]

    patched = admin_training_client.patch(
        f"/api/training/jobs/{job_id}/status",
        json={"status": "DATASET_PREPARATION", "progress": 15},
    )
    assert patched.status_code == 200
    assert patched.json()["job"]["status"] == "DATASET_PREPARATION"

    cancelled = admin_training_client.post(f"/api/training/jobs/{job_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["job"]["status"] == "CANCELLED"


def test_create_job_missing_version_field(admin_training_client):
    response = admin_training_client.post(
        "/api/training/jobs", json={"model_name": "x"}
    )
    assert response.status_code == 400
