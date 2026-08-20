"""Dataset API route tests."""

from __future__ import annotations

import io

from backend.models.dataset import DatasetStatus
from tests.conftest import make_dataset, make_png_bytes


def test_upload_endpoint_success(api_client):
    response = api_client.post(
        "/api/datasets/upload",
        data={"language": "kaithi", "upload_mode": "separate", "hindi_text": "नमस्ते"},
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
        data={"upload_mode": "separate", "hindi_text": "नमस्ते"},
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
        data={"upload_mode": "separate", "hindi_text": "हिंदी अनुवाद"},
        files={"file": ("page.png", io.BytesIO(make_png_bytes()), "image/png")},
    )
    assert response.status_code == 201


def test_upload_requires_hindi_in_separate_mode(api_client):
    response = api_client.post(
        "/api/datasets/upload",
        data={"upload_mode": "separate"},
        files={"file": ("sample.txt", io.BytesIO(b"Kaithi line"), "text/plain")},
    )
    assert response.status_code == 422
    assert "Hindi" in response.json()["error"]


def test_combined_upload_success(api_client):
    payload = b'{"kaithi_script":"sample","hindi":"\xe0\xa4\x85\xe0\xa4\x95"}\n'
    response = api_client.post(
        "/api/datasets/upload",
        data={"upload_mode": "combined"},
        files={"file": ("pairs.jsonl", io.BytesIO(payload), "application/x-ndjson")},
    )
    assert response.status_code == 201
    assert response.json()["success"] is True


def test_combined_upload_requires_file(api_client):
    response = api_client.post(
        "/api/datasets/upload",
        data={"upload_mode": "combined"},
    )
    assert response.status_code == 422
    assert "combined" in response.json()["error"].lower()


def test_combined_pdf_upload_success(api_client):
    response = api_client.post(
        "/api/datasets/upload",
        data={"upload_mode": "combined"},
        files={"file": ("pairs.pdf", io.BytesIO(b"%PDF-1.4\n%EOF"), "application/pdf")},
    )
    assert response.status_code == 201
    assert response.json()["success"] is True


def test_combined_rejects_invalid_extension(api_client):
    response = api_client.post(
        "/api/datasets/upload",
        data={"upload_mode": "combined"},
        files={"file": ("page.png", io.BytesIO(make_png_bytes()), "image/png")},
    )
    assert response.status_code == 422
    assert "combined" in response.json()["error"].lower() or "Unsupported" in response.json()["error"]
