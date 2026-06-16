"""Dataset API route tests."""

from __future__ import annotations

import io

from backend.models.dataset import DatasetStatus
from tests.conftest import make_dataset, make_png_bytes


def test_upload_endpoint_success(api_client):
    response = api_client.post(
        "/api/datasets/upload",
        data={"language": "kaithi", "hindi_text": "नमस्ते"},
        files={"file": ("sample.txt", io.BytesIO(b"Kaithi dataset line"), "text/plain")},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["dataset_id"]
    assert body["status"] == "UPLOADED"
    assert body["file_url"]


def test_upload_invalid_file(api_client):
    response = api_client.post(
        "/api/datasets/upload",
        data={"hindi_text": "नमस्ते"},
        files={"file": ("bad.exe", io.BytesIO(b"bad"), "application/octet-stream")},
    )

    assert response.status_code == 422
    assert response.json()["success"] is False


def test_list_datasets(api_client, db_session):
    make_dataset(db_session, status=DatasetStatus.READY_FOR_TRAINING)

    response = api_client.get("/api/datasets")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert len(body["datasets"]) == 1
    assert body["datasets"][0]["status"] == "READY_FOR_TRAINING"


def test_get_dataset_detail(api_client, db_session):
    dataset = make_dataset(db_session, status=DatasetStatus.PROCESSING)

    response = api_client.get(f"/api/datasets/{dataset.id}")
    assert response.status_code == 200
    assert response.json()["dataset"]["id"] == dataset.id


def test_statistics_endpoint(api_client, db_session):
    make_dataset(db_session, status=DatasetStatus.UPLOADED)
    make_dataset(db_session, status=DatasetStatus.READY_FOR_TRAINING, file_name="b.txt")
    make_dataset(db_session, status=DatasetStatus.FAILED, file_name="c.txt")

    response = api_client.get("/api/datasets/statistics")
    assert response.status_code == 200
    stats = response.json()
    assert stats["total_uploaded"] == 3
    assert stats["processing"] >= 1
    assert stats["ready_for_training"] == 1
    assert stats["failed"] == 1


def test_upload_requires_auth(dataset_app):
    from fastapi.testclient import TestClient

    client = TestClient(dataset_app)
    response = client.post(
        "/api/datasets/upload",
        files={"file": ("sample.txt", io.BytesIO(b"hello"), "text/plain")},
    )
    assert response.status_code == 401


def test_png_upload(api_client):
    response = api_client.post(
        "/api/datasets/upload",
        data={"hindi_text": "हिंदी अनुवाद"},
        files={"file": ("page.png", io.BytesIO(make_png_bytes()), "image/png")},
    )
    assert response.status_code == 201


def test_upload_requires_hindi_text(api_client):
    response = api_client.post(
        "/api/datasets/upload",
        files={"file": ("sample.txt", io.BytesIO(b"Kaithi line"), "text/plain")},
    )
    assert response.status_code == 422
    assert "Hindi" in response.json()["error"]
