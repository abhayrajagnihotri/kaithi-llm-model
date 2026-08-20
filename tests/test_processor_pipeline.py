"""End-to-end DatasetProcessor tests against local storage."""

from __future__ import annotations

import io
import json

from backend.models.dataset import Dataset, DatasetStatus, ProcessingStatus
from backend.services.processor import DatasetProcessor
from backend.services.storage import FOLDER_UPLOADS, upload_file
from tests.conftest import make_png_bytes

KAITHI = "𑂍𑂯𑂲𑂟𑂱"
HINDI = "कहानी"


def _make_uploaded_dataset(
    db,
    *,
    data: bytes,
    file_name: str,
    file_type: str,
    kaithi_text: str | None = None,
    hindi_text: str | None = HINDI,
) -> Dataset:
    file_url, file_path, provider = upload_file(
        data=data,
        filename=file_name,
        content_type=file_type,
        folder=FOLDER_UPLOADS,
    )
    dataset = Dataset(
        user_id="user-123",
        file_name=file_name,
        file_path=file_path,
        file_url=file_url,
        file_type=file_type,
        file_size=len(data),
        storage_provider=provider,
        status=DatasetStatus.UPLOADED,
        metadata_json=json.dumps(
            {"kaithi_text": kaithi_text, "hindi_text": hindi_text}, ensure_ascii=False
        ),
    )
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    return dataset


def test_valid_pair_becomes_ready(db_session, temp_storage_root):
    record = json.dumps({"kaithi_script": KAITHI, "kaithi_text": "", "hindi": HINDI}, ensure_ascii=False)
    dataset = _make_uploaded_dataset(
        db_session, data=record.encode("utf-8"), file_name="pair.json", file_type="application/json"
    )

    result = DatasetProcessor().process(db_session, dataset)

    assert result.success is True
    assert dataset.status == DatasetStatus.READY_FOR_TRAINING
    assert dataset.upload_status == "SUCCESS"
    assert dataset.score is not None and dataset.score > 0
    assert dataset.processing_status == ProcessingStatus.COMPLETED.value
    assert dataset.validation_status == "valid"
    assert dataset.quality_score and dataset.quality_score >= 90
    assert dataset.processed_at is not None


def test_invalid_unicode_rejected(db_session, temp_storage_root):
    record = json.dumps({"kaithi_script": "plain latin", "hindi": HINDI}, ensure_ascii=False)
    dataset = _make_uploaded_dataset(
        db_session, data=record.encode("utf-8"), file_name="bad.json", file_type="application/json"
    )

    result = DatasetProcessor().process(db_session, dataset)

    assert result.success is False
    DatasetProcessor().mark_failed(db_session, dataset, error_message=result.error_message or "failed")
    assert dataset.score == 0.0
    assert dataset.upload_status == "FAILED"


def test_empty_hindi_field_rejected(db_session, temp_storage_root):
    record = json.dumps({"kaithi_script": KAITHI, "hindi": ""}, ensure_ascii=False)
    dataset = _make_uploaded_dataset(
        db_session,
        data=record.encode("utf-8"),
        file_name="empty.json",
        file_type="application/json",
        hindi_text=None,
    )

    result = DatasetProcessor().process(db_session, dataset)

    assert result.success is False


def test_duplicate_dataset_skipped(db_session, temp_storage_root):
    record = json.dumps({"kaithi_script": KAITHI, "hindi": HINDI}, ensure_ascii=False)
    first = _make_uploaded_dataset(
        db_session, data=record.encode("utf-8"), file_name="a.json", file_type="application/json"
    )
    DatasetProcessor().process(db_session, first)
    assert first.status == DatasetStatus.READY_FOR_TRAINING

    second = _make_uploaded_dataset(
        db_session, data=record.encode("utf-8"), file_name="b.json", file_type="application/json"
    )
    result = DatasetProcessor().process(db_session, second)

    assert result.success is False
    assert "duplicate" in (result.error_message or "").lower()


def test_large_jsonl_file_processing(db_session, temp_storage_root):
    lines = [
        json.dumps({"kaithi_script": f"{KAITHI}{i}", "hindi": f"{HINDI}{i}"}, ensure_ascii=False)
        for i in range(500)
    ]
    data = "\n".join(lines).encode("utf-8")
    dataset = _make_uploaded_dataset(
        db_session, data=data, file_name="big.jsonl", file_type="application/x-ndjson"
    )

    result = DatasetProcessor().process(db_session, dataset)

    assert result.success is True
    report = json.loads(dataset.metadata_json)["pipeline_report"]
    assert report["total_records"] == 500
    assert report["valid_records"] == 500


def test_image_upload_uses_metadata_pair(db_session, temp_storage_root):
    dataset = _make_uploaded_dataset(
        db_session,
        data=make_png_bytes(),
        file_name="page.png",
        file_type="image/png",
        kaithi_text=KAITHI,
        hindi_text=HINDI,
    )

    result = DatasetProcessor().process(db_session, dataset)

    assert result.success is True
    assert dataset.status == DatasetStatus.READY_FOR_TRAINING
    assert dataset.upload_status == "SUCCESS"
    assert dataset.score is not None and dataset.score > 0
