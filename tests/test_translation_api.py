"""Production API tests."""

from __future__ import annotations

import io
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.auth import get_current_user, AuthUser
from backend.api.model import router as model_router
from backend.api.translate_prod import (
    get_production_translation_service,
    router as translate_router,
)
from backend.models.database import get_db
from backend.models.model_registry import ModelRegistryStatus
from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.model_lifecycle_service import ModelLifecycleService
from backend.services.model_registry_service import ModelRegistryService
from backend.services.model_server import get_model_server, reset_model_server
from backend.services.translation_service import ProductionTranslationService


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    monkeypatch.setenv("INFERENCE_SIMULATION", "true")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    from backend.config.settings import get_settings

    get_settings.cache_clear()
    reset_model_server()
    yield
    reset_model_server()


def _seed_deployed_model(db_session, temp_storage_root):
    prefix = "kaithi-models/kaithi-llm-v1/1.0.0"
    checkpoint_dir = temp_storage_root / prefix
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    (checkpoint_dir / "config.json").write_text("{}", encoding="utf-8")

    job = TrainingJob(
        job_id="training_job_prod_api",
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
        status=ModelRegistryStatus.EVALUATION_COMPLETED,
    )
    model.evaluation_report_path = "report.json"
    db_session.commit()
    approved = ModelLifecycleService().approve_model(db_session, model.id)
    ModelLifecycleService().deploy_model(db_session, approved.id)


@pytest.fixture
def prod_app(db_session, temp_storage_root, monkeypatch):
    from backend.models.database import get_db

    _seed_deployed_model(db_session, temp_storage_root)

    allowed_types = {
        "image/jpeg",
        "image/jpg",
        "image/png",
        "image/webp",
        "image/tiff",
        "image/bmp",
    }

    async def mock_extract(file):
        content_type = file.content_type or ""
        if content_type not in allowed_types:
            raise ValueError(f"Unsupported image format '{content_type}'.")
        return "𑂩𑂰𑂨𑂹𑂩𑂰"

    mock_ocr = MagicMock()
    mock_ocr.load = MagicMock()
    mock_ocr.extract_text = AsyncMock(side_effect=mock_extract)

    def override_user():
        return AuthUser(id="u1", name="Test", email="t@t.com", role="user")

    def override_db():
        yield db_session

    def override_translation_service():
        return ProductionTranslationService(ocr_service=mock_ocr)

    app = FastAPI()
    app.include_router(translate_router, prefix="/api")
    app.include_router(model_router, prefix="/api")
    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_production_translation_service] = override_translation_service
    return app


@pytest.fixture
def client(prod_app):
    return TestClient(prod_app)


def test_text_translation(client):
    response = client.post(
        "/api/translate/text",
        json={"kaithi_text": "𑂩𑂰𑂨𑂹𑂩𑂰"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["hindi_text"]
    assert body["model_version"]


def test_image_translation_validation(client):
    response = client.post(
        "/api/translate/image",
        files={"image": ("bad.exe", io.BytesIO(b"x"), "application/octet-stream")},
    )
    assert response.status_code == 422


def test_image_translation_empty_request(client):
    response = client.post("/api/translate/image")
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert "please upload an image or enter kaithi text" in body["error"].lower()


def test_text_only_via_image_endpoint(client):
    response = client.post(
        "/api/translate/image",
        data={"kaithi_text": "𑂩𑂰𑂨𑂹𑂩𑂰"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["input_type"] == "TEXT"
    assert body["kaithi_text"]
    assert body["hindi_text"]
    assert body["model_version"]


def test_both_image_and_text(client):
    response = client.post(
        "/api/translate/image",
        data={"kaithi_text": "𑂩𑂰𑂨𑂹𑂩𑂰"},
        files={"image": ("page.png", io.BytesIO(b"fake"), "image/png")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["input_type"] == "BOTH"
    assert body["kaithi_text"]
    assert body["ocr_text"]
    assert body["hindi_text"]


def test_image_only_via_image_endpoint(client):
    response = client.post(
        "/api/translate/image",
        files={"image": ("page.png", io.BytesIO(b"fake"), "image/png")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["input_type"] == "IMAGE"
    assert body["ocr_text"]
    assert body["hindi_text"]


def test_model_version(client, db_session):
    response = client.get("/api/model/version")
    assert response.status_code == 200
    body = response.json()
    assert body["model_name"]
    assert body["version"]
    assert body["loaded"] is True


def test_auth_required():
    app = FastAPI()
    app.include_router(translate_router, prefix="/api")
    client = TestClient(app)
    response = client.post("/api/translate/text", json={"kaithi_text": "test"})
    assert response.status_code == 401
