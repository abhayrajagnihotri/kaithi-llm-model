"""Tests for the dataset version management system (STEP 11)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.models.database import get_db
from backend.models.dataset_version import DatasetVersionStatus
from backend.services.dataset_version_service import DatasetVersionError, DatasetVersionService
from tests.conftest import make_ready_dataset_with_record


@pytest.fixture
def versions_app(db_session, temp_storage_root):
    from backend.api.dataset_versions import router as dataset_versions_router

    def override_db():
        yield db_session

    app = FastAPI()
    app.include_router(dataset_versions_router, prefix="/api")
    app.dependency_overrides[get_db] = override_db
    return app


@pytest.fixture
def admin_versions_client(versions_app, admin_token):
    client = TestClient(versions_app)
    client.cookies.set("kaithi_session", admin_token)
    return client


@pytest.fixture
def user_versions_client(versions_app, auth_token):
    client = TestClient(versions_app)
    client.cookies.set("kaithi_session", auth_token)
    return client


def _seed_ready_datasets(db_session, temp_storage_root):
    make_ready_dataset_with_record(db_session, temp_storage_root, kaithi_text="x", hindi_text="एक")
    make_ready_dataset_with_record(db_session, temp_storage_root, kaithi_text="y", hindi_text="दो")


def test_create_version_persists_metadata(db_session, temp_storage_root):
    _seed_ready_datasets(db_session, temp_storage_root)
    service = DatasetVersionService(db_session)

    version = service.create_version(name="Kaithi Hindi Dataset", description="first cut")

    assert version.version == "v1.0"
    assert version.status == DatasetVersionStatus.DRAFT
    assert version.train_count + version.validation_count + version.test_count == 2
    assert version.storage_path.endswith("/v1.0")
    assert version.train_path and version.validation_path and version.test_path


def test_create_version_requires_pairs(db_session, temp_storage_root):
    service = DatasetVersionService(db_session)
    with pytest.raises(DatasetVersionError):
        service.create_version(name="Empty")


def test_versions_auto_increment_and_no_overwrite(db_session, temp_storage_root):
    _seed_ready_datasets(db_session, temp_storage_root)
    service = DatasetVersionService(db_session)

    first = service.create_version(name="v one")
    second = service.create_version(name="v two")
    assert first.version == "v1.0"
    assert second.version == "v2.0"

    with pytest.raises(DatasetVersionError):
        service.create_version(name="dup", version="v1.0")


def test_mark_ready_and_statistics(db_session, temp_storage_root):
    _seed_ready_datasets(db_session, temp_storage_root)
    service = DatasetVersionService(db_session)
    version = service.create_version(name="ds")

    service.mark_ready(version.id)
    stats = service.get_statistics()

    assert stats["total_versions"] == 1
    assert stats["ready_versions"] == 1
    assert stats["draft_versions"] == 0


def test_delete_version_removes_record(db_session, temp_storage_root):
    _seed_ready_datasets(db_session, temp_storage_root)
    service = DatasetVersionService(db_session)
    version = service.create_version(name="ds")

    assert service.delete_version(version.id) is True
    assert service.get_version(version.id) is None
    assert service.delete_version("missing") is False


def test_api_list_create_and_actions(admin_versions_client, db_session, temp_storage_root):
    _seed_ready_datasets(db_session, temp_storage_root)

    created = admin_versions_client.post(
        "/api/datasets/versions", json={"name": "Kaithi Hindi Dataset"}
    )
    assert created.status_code == 200, created.text
    payload = created.json()
    assert payload["success"] is True
    version_id = payload["version"]["id"]
    assert payload["version"]["version"] == "v1.0"

    listing = admin_versions_client.get("/api/datasets/versions")
    assert listing.status_code == 200
    assert len(listing.json()["versions"]) == 1

    detail = admin_versions_client.get(f"/api/datasets/versions/{version_id}")
    assert detail.status_code == 200
    assert "download_links" in detail.json()

    ready = admin_versions_client.post(f"/api/datasets/versions/{version_id}/ready")
    assert ready.status_code == 200
    assert ready.json()["version"]["status"] == "READY"

    stats = admin_versions_client.get("/api/datasets/versions/stats")
    assert stats.status_code == 200
    assert stats.json()["ready_versions"] == 1

    deleted = admin_versions_client.delete(f"/api/datasets/versions/{version_id}")
    assert deleted.status_code == 200


def test_api_requires_admin(user_versions_client, db_session, temp_storage_root):
    response = user_versions_client.get("/api/datasets/versions")
    assert response.status_code == 403


def test_full_app_versions_route_not_shadowed_by_dataset_id(db_session, temp_storage_root, admin_token):
    """Regression: GET /api/datasets/versions must not match /api/datasets/{dataset_id}."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from backend.api.datasets import router as datasets_router
    from backend.api.dataset_versions import router as dataset_versions_router

    def override_db():
        yield db_session

    app = FastAPI()
    # Mirror production registration order: versions before datasets.
    app.include_router(dataset_versions_router, prefix="/api")
    app.include_router(datasets_router, prefix="/api")
    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    client.cookies.set("kaithi_session", admin_token)

    _seed_ready_datasets(db_session, temp_storage_root)

    listing = client.get("/api/datasets/versions")
    assert listing.status_code == 200, listing.text
    body = listing.json()
    assert "versions" in body
    assert body.get("success") is True

    # Reverse order would shadow this route and return dataset 404 semantics.
    shadowed_app = FastAPI()
    shadowed_app.include_router(datasets_router, prefix="/api")
    shadowed_app.include_router(dataset_versions_router, prefix="/api")
    shadowed_app.dependency_overrides[get_db] = override_db
    shadowed = TestClient(shadowed_app)
    shadowed.cookies.set("kaithi_session", admin_token)
    bad = shadowed.get("/api/datasets/versions")
    assert bad.status_code == 404
