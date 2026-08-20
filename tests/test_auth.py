"""Authentication tests for production APIs."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient
from jose import jwt

from backend.api.auth import get_current_user, require_admin, AuthUser
from backend.api.training import router as training_router


def test_admin_training_start_requires_admin(db_session, auth_token, monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "test-secret")
    monkeypatch.setenv("TRAINING_ENABLED", "true")
    monkeypatch.setenv("TRAINING_THRESHOLD", "999999")
    from backend.config.settings import get_settings

    get_settings.cache_clear()
    from backend.models.database import get_db

    admin_token = jwt.encode(
        {"sub": "admin", "name": "Admin", "email": "a@t.com", "role": "admin"},
        "test-secret",
        algorithm="HS256",
    )

    app = FastAPI()
    app.include_router(training_router, prefix="/api")

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)

    client.cookies.set("kaithi_session", auth_token)
    denied = client.post("/api/training/start", json={"model_name": "test"})
    assert denied.status_code == 403

    client.cookies.set("kaithi_session", admin_token)
    allowed = client.post("/api/training/start", json={"model_name": "test"})
    # Admin passes auth; missing dataset_version yields 400 (not 403).
    assert allowed.status_code == 400
