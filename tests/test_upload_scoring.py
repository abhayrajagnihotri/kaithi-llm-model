"""Upload scoring tests — score must reflect actual upload outcome."""

from __future__ import annotations

import io
import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi import UploadFile

from backend.models.dataset import Dataset, DatasetStatus, UploadStatus
from backend.services.dataset_service import DatasetService
from backend.services.processor import DatasetProcessor
from backend.services.storage import FOLDER_UPLOADS, upload_file
from backend.workers.dataset_tasks import process_dataset_task
from tests.conftest import make_png_bytes

KAITHI = "𑂍𑂯𑂲𑂟𑂱"
HINDI = "कहानी"


class _SessionWrapper:
    """Prevent Celery task teardown from closing the pytest session."""

    def __init__(self, session) -> None:
        self._session = session

    def __getattr__(self, name):
        return getattr(self._session, name)

    def close(self) -> None:
        return None


@pytest.fixture
def task_db(db_session, monkeypatch):
    monkeypatch.setattr(
        "backend.workers.dataset_tasks.SessionLocal",
        lambda: _SessionWrapper(db_session),
    )
    return db_session


def _pdf_extract_mock(*_args, **_kwargs):
    return MagicMock(
        text=f"Kaithi script: {KAITHI}\nHindi translation: {HINDI}",
        method="text_layer",
        processing_stage="TRAINING_READY",
        validation_error=None,
        records=[{"kaithi_script": KAITHI, "hindi": HINDI}],
        ocr_confidence_avg=None,
        pdf_type="text",
        analysis_reason="text layer",
        page_images=[],
        to_metadata=lambda: {"pdf_type": "text", "ocr_status": "skipped"},
    )


def _make_combined_pdf_dataset(db) -> Dataset:
    data = b"%PDF-1.4\nfake"
    file_url, file_path, provider = upload_file(
        data=data,
        filename="pairs.pdf",
        content_type="application/pdf",
        folder=FOLDER_UPLOADS,
    )
    dataset = Dataset(
        user_id="user-a",
        file_name="pairs.pdf",
        file_path=file_path,
        file_url=file_url,
        file_type="application/pdf",
        file_size=len(data),
        storage_provider=provider,
        status=DatasetStatus.UPLOADED,
        upload_status=UploadStatus.PENDING.value,
        metadata_json=json.dumps({"upload_mode": "combined"}, ensure_ascii=False),
    )
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    return dataset


def test_valid_pdf_upload_scores_above_zero(task_db, temp_storage_root, monkeypatch):
    monkeypatch.setattr(
        "backend.services.pdf_extraction.extract_pdf_for_dataset",
        _pdf_extract_mock,
    )
    dataset = _make_combined_pdf_dataset(task_db)

    result = process_dataset_task.run(dataset.id)

    task_db.refresh(dataset)
    assert result["success"] is True
    assert dataset.upload_status == UploadStatus.SUCCESS.value
    assert dataset.score is not None
    assert dataset.score > 0


@pytest.mark.asyncio
async def test_invalid_file_upload_scores_zero(db_session, temp_storage_root, monkeypatch):
    monkeypatch.setattr(
        "backend.services.dataset_service.process_dataset_task.delay",
        lambda dataset_id: None,
    )

    service = DatasetService(db_session)
    upload = UploadFile(filename="bad.exe", file=io.BytesIO(b"binary"))

    result = await service.upload_dataset(
        user_id="user-b",
        file=upload,
        upload_mode="separate",
        hindi_text=HINDI,
    )

    assert result.success is False
    assert result.error is not None


def test_invalid_file_processing_scores_zero(task_db, temp_storage_root):
    record = json.dumps({"kaithi_script": "plain latin", "hindi": HINDI}, ensure_ascii=False)
    file_url, file_path, provider = upload_file(
        data=record.encode("utf-8"),
        filename="bad.json",
        content_type="application/json",
        folder=FOLDER_UPLOADS,
    )
    dataset = Dataset(
        user_id="user-c",
        file_name="bad.json",
        file_path=file_path,
        file_url=file_url,
        file_type="application/json",
        file_size=len(record),
        storage_provider=provider,
        status=DatasetStatus.UPLOADED,
        upload_status=UploadStatus.PENDING.value,
        metadata_json=json.dumps({"hindi_text": HINDI}, ensure_ascii=False),
    )
    task_db.add(dataset)
    task_db.commit()

    result = process_dataset_task.run(dataset.id)

    task_db.refresh(dataset)
    assert result["success"] is False
    assert dataset.upload_status == UploadStatus.FAILED.value
    assert dataset.score == 0.0
    assert dataset.validation_score == 0.0


def test_storage_failure_scores_zero(task_db, temp_storage_root, monkeypatch):
    dataset = Dataset(
        user_id="user-d",
        file_name="missing.json",
        file_path="uploads/does-not-exist/missing.json",
        file_url="uploads/does-not-exist/missing.json",
        file_type="application/json",
        file_size=10,
        storage_provider="local",
        status=DatasetStatus.UPLOADED,
        upload_status=UploadStatus.PENDING.value,
    )
    task_db.add(dataset)
    task_db.commit()

    monkeypatch.setattr(
        "backend.workers.dataset_tasks.get_storage_service",
        lambda: MagicMock(exists=lambda _path: False),
    )

    result = process_dataset_task.run(dataset.id)

    task_db.refresh(dataset)
    assert result["success"] is False
    assert result["score"] == 0.0
    assert dataset.upload_status == UploadStatus.FAILED.value
    assert dataset.score == 0.0


def test_different_uploads_get_different_scores(task_db, temp_storage_root):
    good = json.dumps({"kaithi_script": KAITHI, "hindi": HINDI}, ensure_ascii=False)
    weak = json.dumps({"kaithi_script": "x", "hindi": "y"}, ensure_ascii=False)

    def _create(data: bytes, user_id: str) -> Dataset:
        file_url, file_path, provider = upload_file(
            data=data,
            filename="pair.json",
            content_type="application/json",
            folder=FOLDER_UPLOADS,
        )
        row = Dataset(
            user_id=user_id,
            file_name="pair.json",
            file_path=file_path,
            file_url=file_url,
            file_type="application/json",
            file_size=len(data),
            storage_provider=provider,
            status=DatasetStatus.UPLOADED,
            upload_status=UploadStatus.PENDING.value,
            metadata_json=json.dumps({"hindi_text": HINDI}, ensure_ascii=False),
        )
        task_db.add(row)
        task_db.commit()
        task_db.refresh(row)
        return row

    good_dataset = _create(good.encode("utf-8"), "user-good")
    weak_dataset = _create(weak.encode("utf-8"), "user-weak")

    assert process_dataset_task.run(good_dataset.id)["success"] is True
    assert process_dataset_task.run(weak_dataset.id)["success"] is False

    task_db.refresh(good_dataset)
    task_db.refresh(weak_dataset)

    assert good_dataset.score is not None and good_dataset.score > 0
    assert weak_dataset.score == 0.0
    assert good_dataset.score != weak_dataset.score
