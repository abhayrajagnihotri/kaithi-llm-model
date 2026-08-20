"""Upload-mode validation tests."""

from __future__ import annotations

import io

import pytest
from fastapi import UploadFile

from backend.models.dataset import Dataset, DatasetStatus
from backend.services.dataset_service import DatasetService
from backend.services.upload_validation import UploadMode, validate_upload_inputs
from tests.conftest import make_png_bytes


def test_validate_separate_requires_kaithi():
    result = validate_upload_inputs(
        UploadMode.SEPARATE,
        file=None,
        hindi_file=None,
        kaithi_text=None,
        hindi_text="हिंदी",
    )
    assert result.valid is False
    assert "Kaithi" in (result.error or "")


def test_validate_separate_requires_hindi():
    result = validate_upload_inputs(
        UploadMode.SEPARATE,
        file=UploadFile(filename="sample.txt", file=io.BytesIO(b"kaithi")),
        hindi_file=None,
        kaithi_text=None,
        hindi_text=None,
    )
    assert result.valid is False
    assert "Hindi" in (result.error or "")


def test_validate_separate_accepts_text_only():
    result = validate_upload_inputs(
        UploadMode.SEPARATE,
        file=None,
        hindi_file=None,
        kaithi_text="𑂍𑂯𑂲𑂟𑂱",
        hindi_text="कहानी",
    )
    assert result.valid is True


def test_validate_combined_requires_file():
    result = validate_upload_inputs(
        UploadMode.COMBINED,
        file=None,
        hindi_file=None,
        kaithi_text=None,
        hindi_text=None,
    )
    assert result.valid is False
    assert "combined" in (result.error or "").lower()


@pytest.mark.asyncio
async def test_separate_text_only_upload_persists_dataset(db_session, temp_storage_root, monkeypatch):
    monkeypatch.setattr(
        "backend.services.dataset_service.process_dataset_task.delay",
        lambda dataset_id: None,
    )

    service = DatasetService(db_session)
    result = await service.upload_dataset(
        user_id="user-123",
        upload_mode="separate",
        kaithi_text="𑂍𑂯𑂲𑂟𑂱",
        hindi_text="कहानी",
    )

    assert result.success is True
    saved = db_session.get(Dataset, result.dataset_id)
    assert saved is not None
    assert saved.file_name == "kaithi-hindi-pair.json"


@pytest.mark.asyncio
async def test_combined_upload_persists_dataset(db_session, temp_storage_root, monkeypatch):
    monkeypatch.setattr(
        "backend.services.dataset_service.process_dataset_task.delay",
        lambda dataset_id: None,
    )

    service = DatasetService(db_session)
    payload = b'{"kaithi_script":"test","hindi":"test"}\n'
    upload = UploadFile(filename="pairs.jsonl", file=io.BytesIO(payload))

    result = await service.upload_dataset(
        user_id="user-123",
        upload_mode="combined",
        file=upload,
    )

    assert result.success is True
    saved = db_session.get(Dataset, result.dataset_id)
    assert saved is not None
    assert saved.file_name == "pairs.jsonl"


@pytest.mark.asyncio
async def test_separate_hindi_file_upload(db_session, temp_storage_root, monkeypatch):
    monkeypatch.setattr(
        "backend.services.dataset_service.process_dataset_task.delay",
        lambda dataset_id: None,
    )

    service = DatasetService(db_session)
    hindi_upload = UploadFile(filename="hindi.txt", file=io.BytesIO("हिंदी अनुवाद".encode("utf-8")))

    result = await service.upload_dataset(
        user_id="user-123",
        upload_mode="separate",
        kaithi_text="𑂍𑂯𑂲𑂟𑂱",
        hindi_file=hindi_upload,
    )

    assert result.success is True


@pytest.mark.asyncio
async def test_combined_pdf_upload_persists_dataset(db_session, temp_storage_root, monkeypatch):
    monkeypatch.setattr(
        "backend.services.dataset_service.process_dataset_task.delay",
        lambda dataset_id: None,
    )

    service = DatasetService(db_session)
    upload = UploadFile(filename="pairs.pdf", file=io.BytesIO(b"%PDF-1.4\n%EOF"))

    result = await service.upload_dataset(
        user_id="user-123",
        upload_mode="combined",
        file=upload,
    )

    assert result.success is True
    saved = db_session.get(Dataset, result.dataset_id)
    assert saved is not None
    assert saved.file_name == "pairs.pdf"
