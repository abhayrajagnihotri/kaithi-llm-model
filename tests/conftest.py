"""Shared pytest fixtures for dataset system tests."""

from __future__ import annotations

import io
from collections.abc import Generator
from typing import Optional

import pytest
from jose import jwt
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.config.settings import get_settings
from backend.config.training import clear_training_config_cache
from backend.models.database import Base, get_db
from backend.models.dataset import Dataset, DatasetStatus
from backend.services.storage import FOLDER_TRAINING_READY, upload_file, reset_storage_service
from backend.services.training_lock import reset_training_lock


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    import os

    os.environ.setdefault("INFERENCE_SIMULATION", "true")
    get_settings.cache_clear()
    reset_storage_service()
    reset_training_lock()
    clear_training_config_cache()
    yield
    get_settings.cache_clear()
    reset_storage_service()
    reset_training_lock()
    clear_training_config_cache()


@pytest.fixture
def training_env(monkeypatch, tmp_path):
    monkeypatch.setenv("TRAINING_THRESHOLD", "2")
    monkeypatch.setenv("MIN_VALIDATION_SCORE", "85")
    monkeypatch.setenv("TRAINING_ENABLED", "true")
    monkeypatch.setenv("TRAINING_SIMULATION", "true")
    monkeypatch.setenv("TRAINING_OUTPUT_ROOT", str(tmp_path / "training"))
    root = tmp_path / "storage"
    root.mkdir()
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_ROOT", str(root))
    get_settings.cache_clear()
    clear_training_config_cache()
    reset_storage_service()
    return root


@pytest.fixture
def temp_storage_root(training_env):
    return training_env


@pytest.fixture
def db_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)


@pytest.fixture
def db_session(db_engine) -> Generator[Session, None, None]:
    session_factory = sessionmaker(bind=db_engine, autocommit=False, autoflush=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def auth_token(monkeypatch) -> str:
    monkeypatch.setenv("AUTH_SECRET", "test-secret")
    get_settings.cache_clear()
    return jwt.encode(
        {
            "sub": "user-123",
            "name": "Test User",
            "email": "test@example.com",
            "role": "user",
        },
        "test-secret",
        algorithm="HS256",
    )


@pytest.fixture
def admin_token(monkeypatch) -> str:
    monkeypatch.setenv("AUTH_SECRET", "test-secret")
    get_settings.cache_clear()
    return jwt.encode(
        {
            "sub": "admin-1",
            "name": "Admin User",
            "email": "admin@example.com",
            "role": "admin",
        },
        "test-secret",
        algorithm="HS256",
    )


@pytest.fixture
def admin_client(dataset_app, admin_token):
    from fastapi.testclient import TestClient

    client = TestClient(dataset_app)
    client.cookies.set("kaithi_session", admin_token)
    return client


@pytest.fixture
def dataset_app(db_session, temp_storage_root, monkeypatch):
    """Minimal FastAPI app with dataset routes only (no ML dependencies)."""
    from fastapi import FastAPI
    from backend.api.datasets import router as datasets_router

    def override_db():
        yield db_session

    monkeypatch.setattr(
        "backend.services.dataset_service.process_dataset_task.delay",
        lambda dataset_id: None,
    )

    app = FastAPI()
    app.include_router(datasets_router, prefix="/api")
    app.dependency_overrides[get_db] = override_db
    return app


@pytest.fixture
def api_client(dataset_app, auth_token):
    from fastapi.testclient import TestClient

    client = TestClient(dataset_app)
    client.cookies.set("kaithi_session", auth_token)
    return client


def make_png_bytes(width: int = 100, height: int = 100) -> bytes:
    image = Image.new("RGB", (width, height))
    pixels = image.load()
    for x in range(width):
        for y in range(height):
            pixels[x, y] = (x % 250, y % 200, (x + y) % 255)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def make_dataset(
    db: Session,
    *,
    user_id: str = "user-123",
    status: DatasetStatus = DatasetStatus.UPLOADED,
    content_hash: Optional[str] = None,
    file_name: str = "sample.txt",
    validation_score: Optional[float] = 0.95,
    file_path: Optional[str] = None,
    file_url: Optional[str] = None,
) -> Dataset:
    dataset = Dataset(
        user_id=user_id,
        file_name=file_name,
        file_path=file_path or "kaithi-datasets/uploads/test.txt",
        file_url=file_url or "file:///tmp/test.txt",
        file_type="text/plain",
        file_size=12,
        storage_provider="local",
        status=status,
        content_hash=content_hash,
        validation_score=validation_score,
    )
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    return dataset


def make_ready_dataset_with_record(
    db: Session,
    temp_storage_root,
    *,
    kaithi_text: str = "𑂩𑂰𑂨𑂹𑂩𑂰",
    hindi_text: str = "राम",
    validation_score: float = 0.95,
) -> Dataset:
    import json

    record = json.dumps(
        {
            "instruction": "Translate Kaithi script to Hindi",
            "input": kaithi_text,
            "output": hindi_text,
        },
        ensure_ascii=False,
    )
    file_url, file_path, _ = upload_file(
        data=record.encode("utf-8"),
        filename="training_data.jsonl",
        content_type="application/x-ndjson",
        folder=FOLDER_TRAINING_READY,
    )
    return make_dataset(
        db,
        status=DatasetStatus.READY_FOR_TRAINING,
        file_name="training_data.jsonl",
        file_path=file_path,
        file_url=file_url,
        validation_score=validation_score,
    )
