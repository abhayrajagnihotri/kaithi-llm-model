"""Model serving and inference API tests."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.auth import AuthUser, get_current_user
from backend.api.translate_prod import get_production_translation_service, router as translate_router
from backend.models.database import get_db
from backend.models.model_registry import ModelRegistry, ModelRegistryStatus
from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.model_lifecycle_service import ModelLifecycleService
from backend.services.model_registry_service import ModelRegistryService
from backend.services.model_server import reset_model_server
from backend.services.translation_service import ProductionTranslationService


def _translation_service() -> ProductionTranslationService:
    mock_ocr = MagicMock()
    mock_ocr.load = MagicMock()
    return ProductionTranslationService(ocr_service=mock_ocr)


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    monkeypatch.setenv("INFERENCE_SIMULATION", "true")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    from backend.config.settings import get_settings

    get_settings.cache_clear()
    reset_model_server()
    yield
    reset_model_server()


def _deployed_model(db_session, temp_storage_root) -> ModelRegistry:
    prefix = "kaithi-models/kaithi-llm-v1/1.0.0"
    checkpoint_dir = temp_storage_root / prefix
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    (checkpoint_dir / "config.json").write_text("{}", encoding="utf-8")
    (checkpoint_dir / "tokenizer.json").write_text("{}", encoding="utf-8")

    job = TrainingJob(
        job_id="training_job_serve",
        dataset_count=2,
        dataset_version="ds-v1",
        status=TrainingJobStatus.COMPLETED,
        model_version="1.0.0",
        output_model_path=prefix,
    )
    db_session.add(job)
    db_session.commit()

    model = ModelRegistryService().register_from_job(
        db_session,
        job,
        model_name="kaithi-llm-v1",
        promote_to_production=False,
        status=ModelRegistryStatus.TRAINED,
    )
    model.evaluation_report_path = "kaithi-models/evaluation-reports/eval-001/report.json"
    model.status = ModelRegistryStatus.EVALUATION_COMPLETED
    db_session.commit()
    approved = ModelLifecycleService().approve_model(db_session, model.id)
    return ModelLifecycleService().deploy_model(db_session, approved.id)


@pytest.fixture
def inference_app(db_session, temp_storage_root):
    _deployed_model(db_session, temp_storage_root)

    def override_user():
        return AuthUser(id="u1", name="Test", email="t@t.com", role="user")

    def override_db():
        yield db_session

    app = FastAPI()
    app.include_router(translate_router, prefix="/api")
    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_production_translation_service] = _translation_service
    return app


@pytest.fixture
def client(inference_app):
    return TestClient(inference_app)


def test_no_deployed_model_returns_error(db_session, temp_storage_root, monkeypatch):
    monkeypatch.setenv("INFERENCE_SIMULATION", "true")
    from backend.config.settings import get_settings

    get_settings.cache_clear()
    reset_model_server()

    def override_user():
        return AuthUser(id="u1", name="Test", email="t@t.com", role="user")

    def override_db():
        yield db_session

    app = FastAPI()
    app.include_router(translate_router, prefix="/api")
    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_production_translation_service] = _translation_service

    response = TestClient(app).post("/api/translate", json={"text": "𑂍𑂯𑂲𑂟𑂱"})
    assert response.status_code == 503


def test_translate_with_deployed_model(client):
    response = client.post("/api/translate", json={"text": "𑂍𑂯𑂲𑂟𑂱"})
    assert response.status_code == 200
    body = response.json()
    assert body["input"] == "𑂍𑂯𑂲𑂟𑂱"
    assert body["translation"]
    assert body["model_version"] == "kaithi-llm-v1"


def test_new_deployment_replaces_loaded_model(db_session, temp_storage_root, monkeypatch):
    first = _deployed_model(db_session, temp_storage_root)

    prefix2 = "kaithi-models/kaithi-llm-v1/2.0.0"
    checkpoint_dir = temp_storage_root / prefix2
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    (checkpoint_dir / "config.json").write_text("{}", encoding="utf-8")

    job2 = TrainingJob(
        job_id="training_job_serve_2",
        dataset_count=2,
        dataset_version="ds-v2",
        status=TrainingJobStatus.COMPLETED,
        model_version="2.0.0",
        output_model_path=prefix2,
    )
    db_session.add(job2)
    db_session.commit()
    model2 = ModelRegistryService().register_from_job(
        db_session,
        job2,
        model_name="kaithi-llm-v1",
        status=ModelRegistryStatus.EVALUATION_COMPLETED,
    )
    model2.evaluation_report_path = "report.json"
    db_session.commit()
    approved2 = ModelLifecycleService().approve_model(db_session, model2.id)
    deployed2 = ModelLifecycleService().deploy_model(db_session, approved2.id)

    from backend.services.model_server import get_model_server

    info = get_model_server().get_version_info()
    assert info.registry_id == deployed2.id
    assert info.version == "2.0.0"

    db_session.refresh(first)
    assert first.status == ModelRegistryStatus.ARCHIVED
