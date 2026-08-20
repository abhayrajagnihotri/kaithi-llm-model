"""Admin processing dashboard API tests."""

from __future__ import annotations

import json

from backend.models.dataset import Dataset, DatasetStatus
from tests.conftest import make_dataset, make_ready_dataset_with_record


def _set_pipeline_report(db, dataset, *, total, valid, rejected, duplicate, quality):
    dataset.processing_status = "completed"
    dataset.quality_score = quality
    dataset.metadata_json = json.dumps(
        {
            "pipeline_report": {
                "total_records": total,
                "valid_records": valid,
                "rejected_records": rejected,
                "duplicate_records": duplicate,
                "average_quality_score": quality,
            }
        }
    )
    db.add(dataset)
    db.commit()


def test_processing_queue_requires_admin(api_client):
    response = api_client.get("/api/datasets/admin/processing-queue")
    assert response.status_code == 403


def test_processing_queue_counts(admin_client, db_session):
    make_dataset(db_session, status=DatasetStatus.UPLOADED)  # pending by default
    d2 = make_dataset(db_session, status=DatasetStatus.READY_FOR_TRAINING, file_name="b.txt")
    d2.processing_status = "completed"
    d3 = make_dataset(db_session, status=DatasetStatus.FAILED, file_name="c.txt")
    d3.processing_status = "failed"
    db_session.commit()

    response = admin_client.get("/api/datasets/admin/processing-queue")
    assert response.status_code == 200
    body = response.json()
    assert body["pending"] >= 1
    assert body["completed"] >= 1
    assert body["failed"] >= 1


def test_processing_stats_aggregates(admin_client, db_session):
    d1 = make_dataset(db_session, status=DatasetStatus.READY_FOR_TRAINING)
    _set_pipeline_report(db_session, d1, total=10, valid=8, rejected=2, duplicate=1, quality=90.0)
    d2 = make_dataset(db_session, status=DatasetStatus.READY_FOR_TRAINING, file_name="b.txt")
    _set_pipeline_report(db_session, d2, total=5, valid=5, rejected=0, duplicate=0, quality=80.0)

    response = admin_client.get("/api/datasets/admin/processing-stats")
    assert response.status_code == 200
    body = response.json()
    assert body["total_records"] == 15
    assert body["valid_records"] == 13
    assert body["rejected_records"] == 2
    assert body["duplicate_records"] == 1
    assert body["average_quality_score"] == 85.0


def test_generate_training_dataset(admin_client, db_session, temp_storage_root):
    for i in range(5):
        make_ready_dataset_with_record(
            db_session, temp_storage_root, kaithi_text=f"k{i}", hindi_text=f"ह{i}"
        )

    response = admin_client.post("/api/datasets/admin/generate-training-dataset")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["counts"]["total"] == 5
    assert "train" in body["paths"]


def test_generate_training_dataset_empty(admin_client, db_session, temp_storage_root):
    response = admin_client.post("/api/datasets/admin/generate-training-dataset")
    assert response.status_code == 422
    assert response.json()["success"] is False
