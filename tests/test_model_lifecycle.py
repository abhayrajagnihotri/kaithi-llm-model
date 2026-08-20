"""Tests for model registry lifecycle management."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.models.database import get_db
from backend.models.model_registry import ModelRegistry, ModelRegistryStatus
from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.model_lifecycle_service import ModelLifecycleError, ModelLifecycleService
from backend.services.model_registry_service import ModelRegistryService


@pytest.fixture
def models_app(db_session):
    from backend.api.model_registry import router as model_registry_router

    def override_db():
        yield db_session

    app = FastAPI()
    app.include_router(model_registry_router, prefix="/api")
    app.dependency_overrides[get_db] = override_db
    return app


@pytest.fixture
def admin_models_client(models_app, admin_token):
    client = TestClient(models_app)
    client.cookies.set("kaithi_session", admin_token)
    return client


def _register_trained(db_session, *, name: str = "kaithi-llm-v1") -> ModelRegistry:
    job = TrainingJob(
        job_id="training_job_lifecycle",
        dataset_count=10,
        dataset_version="ds-v1",
        status=TrainingJobStatus.COMPLETED,
        model_version="1.0.0",
        output_model_path=f"kaithi-models/{name}/1.0.0",
    )
    db_session.add(job)
    db_session.commit()
    return ModelRegistryService().register_from_job(
        db_session,
        job,
        model_name=name,
        promote_to_production=False,
        status=ModelRegistryStatus.TRAINED,
    )


def _mark_evaluated(model: ModelRegistry, db_session, *, passed: bool = True) -> ModelRegistry:
    model.evaluation_report_path = "kaithi-models/evaluation-reports/eval-001/evaluation_report.json"
    model.accuracy = 92.0 if passed else 70.0
    model.status = (
        ModelRegistryStatus.EVALUATION_COMPLETED if passed else ModelRegistryStatus.NEEDS_REVIEW
    )
    db_session.commit()
    db_session.refresh(model)
    return model


def test_trained_model_appears_in_registry(db_session):
    model = _register_trained(db_session)
    models = ModelRegistryService().list_models(db_session)
    assert any(entry.id == model.id for entry in models)
    assert model.status == ModelRegistryStatus.TRAINED
    assert model.dataset_version == "ds-v1"


def test_evaluated_model_can_be_approved(db_session):
    model = _mark_evaluated(_register_trained(db_session), db_session, passed=False)
    service = ModelLifecycleService()

    approved = service.approve_model(db_session, model.id)
    assert approved.status == ModelRegistryStatus.APPROVED


def test_unapproved_model_cannot_deploy(db_session):
    model = _mark_evaluated(_register_trained(db_session), db_session)
    service = ModelLifecycleService()

    with pytest.raises(ModelLifecycleError):
        service.deploy_model(db_session, model.id)


def test_only_approved_model_can_deploy(db_session):
    model = _mark_evaluated(_register_trained(db_session), db_session)
    lifecycle = ModelLifecycleService()
    approved = lifecycle.approve_model(db_session, model.id)
    deployed = lifecycle.deploy_model(db_session, approved.id)

    assert deployed.status == ModelRegistryStatus.DEPLOYED
    assert deployed.deployed_at is not None


def test_deploying_new_model_archives_old(db_session):
    lifecycle = ModelLifecycleService()
    first = lifecycle.approve_model(
        db_session, _mark_evaluated(_register_trained(db_session, name="kaithi-llm-v1"), db_session).id
    )
    first_deployed = lifecycle.deploy_model(db_session, first.id)

    second_job = TrainingJob(
        job_id="training_job_lifecycle_2",
        dataset_count=10,
        dataset_version="ds-v2",
        status=TrainingJobStatus.COMPLETED,
        model_version="1.0.1",
        output_model_path="kaithi-models/kaithi-llm-v1/1.0.1",
    )
    db_session.add(second_job)
    db_session.commit()
    second = ModelRegistryService().register_from_job(
        db_session,
        second_job,
        model_name="kaithi-llm-v1",
        status=ModelRegistryStatus.TRAINED,
    )
    second = _mark_evaluated(second, db_session)
    second = lifecycle.approve_model(db_session, second.id)
    lifecycle.deploy_model(db_session, second.id)

    db_session.refresh(first_deployed)
    assert first_deployed.status == ModelRegistryStatus.ARCHIVED
    assert second.status == ModelRegistryStatus.DEPLOYED

    active = lifecycle.get_active_model(db_session, "kaithi-llm-v1")
    assert active is not None
    assert active.id == second.id


def test_archive_model(db_session):
    lifecycle = ModelLifecycleService()
    model = lifecycle.approve_model(
        db_session, _mark_evaluated(_register_trained(db_session), db_session).id
    )
    deployed = lifecycle.deploy_model(db_session, model.id)
    archived = lifecycle.archive_model(db_session, deployed.id)

    assert archived.status == ModelRegistryStatus.ARCHIVED
    assert lifecycle.get_active_model(db_session, "kaithi-llm-v1") is None


def test_list_models_api(admin_models_client, db_session):
    _register_trained(db_session)
    response = admin_models_client.get("/api/models")
    assert response.status_code == 200
    body = response.json()
    assert len(body["models"]) >= 1
