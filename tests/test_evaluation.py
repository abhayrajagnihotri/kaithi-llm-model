"""Tests for admin-triggered model evaluation."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sqlalchemy import func, select

from backend.models.evaluation_job import EvaluationJob, EvaluationJobStatus
from backend.models.model_registry import ModelRegistry, ModelRegistryStatus
from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.dataset_version_service import DatasetVersionService
from backend.services.evaluation_job_service import EvaluationJobError, EvaluationJobService
from backend.services.evaluation_pipeline import EvaluationPipelineService
from backend.services.model_registry_service import ModelRegistryService
from backend.services.training_monitor import TrainingMonitorService
from tests.conftest import make_ready_dataset_with_record


@pytest.fixture
def evaluation_app(db_session, temp_storage_root):
    from backend.api.evaluation import router as evaluation_router

    from backend.models.database import get_db

    def override_db():
        yield db_session

    app = FastAPI()
    app.include_router(evaluation_router, prefix="/api")
    app.dependency_overrides[get_db] = override_db
    return app


@pytest.fixture
def admin_evaluation_client(evaluation_app, admin_token):
    client = TestClient(evaluation_app)
    client.cookies.set("kaithi_session", admin_token)
    return client


def _ready_version(db_session, temp_storage_root):
    make_ready_dataset_with_record(db_session, temp_storage_root, kaithi_text="x", hindi_text="एक")
    make_ready_dataset_with_record(db_session, temp_storage_root, kaithi_text="y", hindi_text="दो")
    service = DatasetVersionService(db_session)
    version = service.create_version(name="Kaithi Hindi Dataset")
    return service.mark_ready(version.id)


def _trained_model(db_session, temp_storage_root) -> ModelRegistry:
    make_ready_dataset_with_record(db_session, temp_storage_root, kaithi_text="a", hindi_text="अ")
    job = TrainingJob(
        job_id="training_job_eval",
        dataset_count=2,
        dataset_version="eval-v1",
        status=TrainingJobStatus.COMPLETED,
        model_version="1.0.0",
        output_model_path="kaithi-models/kaithi-llm-v1/training_job_eval",
    )
    db_session.add(job)
    db_session.commit()
    return ModelRegistryService().register_from_job(
        db_session,
        job,
        model_name="kaithi-llm-v1",
        promote_to_production=False,
        status=ModelRegistryStatus.TRAINED,
    )


def test_no_evaluation_without_admin_trigger(db_session, temp_storage_root):
    _trained_model(db_session, temp_storage_root)
    assert TrainingMonitorService().evaluate(db_session) is None
    count = db_session.scalar(select(func.count()).select_from(EvaluationJob)) or 0
    assert count == 0


def test_manual_start_dispatches_evaluation_task(db_session, temp_storage_root, monkeypatch):
    dispatched: list[str] = []
    model = _trained_model(db_session, temp_storage_root)
    version = _ready_version(db_session, temp_storage_root)

    monkeypatch.setattr(
        "backend.workers.evaluation_tasks.run_evaluation_job.delay",
        lambda job_id: dispatched.append(job_id),
    )

    job = EvaluationJobService().start_evaluation(
        db_session,
        model_version=model.model_name,
        evaluation_dataset=version.version,
        created_by="admin-1",
    )

    assert job.status == EvaluationJobStatus.QUEUED
    assert len(dispatched) == 1
    assert dispatched[0] == job.id


def test_evaluation_pipeline_completes(db_session, temp_storage_root, training_env, monkeypatch):
    monkeypatch.setattr(
        "backend.workers.evaluation_tasks.run_evaluation_job.delay",
        lambda job_id: None,
    )

    model = _trained_model(db_session, temp_storage_root)
    version = _ready_version(db_session, temp_storage_root)
    job = EvaluationJobService().start_evaluation(
        db_session,
        model_version=model.model_name,
        evaluation_dataset=version.version,
        dispatch=False,
    )

    result = EvaluationPipelineService().run(db_session, job.id)
    assert result["success"] is True

    db_session.refresh(job)
    db_session.refresh(model)
    refreshed_job = db_session.get(type(job), job.id)
    refreshed_model = db_session.get(ModelRegistry, model.id)

    assert refreshed_job.status == EvaluationJobStatus.COMPLETED
    assert refreshed_job.metrics_json
    assert refreshed_job.report_path
    assert refreshed_model.status in {
        ModelRegistryStatus.EVALUATION_COMPLETED,
        ModelRegistryStatus.NEEDS_REVIEW,
    }


def test_evaluation_start_api(admin_evaluation_client, db_session, temp_storage_root, monkeypatch):
    monkeypatch.setattr(
        "backend.workers.evaluation_tasks.run_evaluation_job.delay",
        lambda job_id: None,
    )
    model = _trained_model(db_session, temp_storage_root)
    version = _ready_version(db_session, temp_storage_root)

    response = admin_evaluation_client.post(
        "/api/evaluation/start",
        json={
            "model_version": model.model_name,
            "evaluation_dataset": version.version,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "queued"
    assert body["evaluation_id"].startswith("evaluation_job_")


def test_evaluation_rejects_missing_model(db_session, temp_storage_root):
    version = _ready_version(db_session, temp_storage_root)
    with pytest.raises(EvaluationJobError):
        EvaluationJobService().start_evaluation(
            db_session,
            model_version="missing-model",
            evaluation_dataset=version.version,
            dispatch=False,
        )
