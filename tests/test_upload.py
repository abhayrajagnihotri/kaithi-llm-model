"""Dataset upload service tests."""

from __future__ import annotations

import io

import pytest
from fastapi import UploadFile

from backend.models.dataset import Dataset, DatasetStatus
from backend.services.dataset_service import DatasetService
from tests.conftest import make_png_bytes


@pytest.mark.asyncio
async def test_successful_upload_persists_dataset(db_session, temp_storage_root, monkeypatch):
    monkeypatch.setattr(
        "backend.services.dataset_service.process_dataset_task.delay",
        lambda dataset_id: None,
    )

    service = DatasetService(db_session)
    upload = UploadFile(filename="sample.txt", file=io.BytesIO(b"Kaithi text sample"))

    result = await service.upload_dataset(
        user_id="user-123",
        file=upload,
        upload_mode="separate",
        hindi_text="हिंदी अनुवाद",
    )

    assert result.success is True
    assert result.dataset_id is not None
    assert result.status == DatasetStatus.UPLOADED.value
    assert result.file_url is not None

    saved = db_session.get(Dataset, result.dataset_id)
    assert saved is not None
    assert saved.user_id == "user-123"
    assert saved.file_size > 0
    assert saved.storage_provider == "local"


@pytest.mark.asyncio
async def test_invalid_file_rejected(db_session, temp_storage_root, monkeypatch):
    monkeypatch.setattr(
        "backend.services.dataset_service.process_dataset_task.delay",
        lambda dataset_id: None,
    )

    service = DatasetService(db_session)
    upload = UploadFile(filename="bad.exe", file=io.BytesIO(b"binary"))

    result = await service.upload_dataset(
        user_id="user-123",
        file=upload,
        upload_mode="separate",
        hindi_text="हिंदी अनुवाद",
    )

    assert result.success is False
    assert result.error is not None
    from sqlalchemy import func, select

    assert db_session.scalar(select(func.count()).select_from(Dataset)) == 0


@pytest.mark.asyncio
async def test_image_upload_saved(db_session, temp_storage_root, monkeypatch):
    monkeypatch.setattr(
        "backend.services.dataset_service.process_dataset_task.delay",
        lambda dataset_id: None,
    )

    service = DatasetService(db_session)
    upload = UploadFile(filename="page.png", file=io.BytesIO(make_png_bytes()))

    result = await service.upload_dataset(
        user_id="user-123",
        file=upload,
        upload_mode="separate",
        hindi_text="हिंदी अनुवाद",
    )

    assert result.success is True
    saved = db_session.get(Dataset, result.dataset_id)
    assert saved.file_type == "image/png"


@pytest.mark.asyncio
async def test_missing_hindi_text_rejected(db_session, temp_storage_root, monkeypatch):
    monkeypatch.setattr(
        "backend.services.dataset_service.process_dataset_task.delay",
        lambda dataset_id: None,
    )

    service = DatasetService(db_session)
    upload = UploadFile(filename="sample.txt", file=io.BytesIO(b"Kaithi text sample"))

    result = await service.upload_dataset(user_id="user-123", file=upload, upload_mode="separate", hindi_text="  ")

    assert result.success is False
    assert result.error is not None
    assert "Hindi" in result.error
