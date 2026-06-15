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


@pytest.fixture
def prod_app(db_session, monkeypatch):
    from backend.models.database import get_db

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
        service = ProductionTranslationService(ocr_service=mock_ocr)
        get_model_server().load_model(version="1.0.0")
        return service

    app = FastAPI()
    app.include_router(translate_router, prefix="/api")
    app.include_router(model_router, prefix="/api")
    app.dependency_overrides[get_current_user] = override_user
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_production_translation_service] = override_translation_service
    get_model_server().load_model(version="1.0.0")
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
