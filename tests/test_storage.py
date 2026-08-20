"""Storage service tests."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError

from backend.config.settings import get_settings
from backend.services.storage import (
    StorageError,
    delete_file,
    generate_object_path,
    get_file_url,
    get_storage_service,
    reset_storage_service,
    upload_file,
)


def test_generate_object_path():
    path = generate_object_path("kaithi-datasets/uploads", "sample.txt")
    assert path.startswith("kaithi-datasets/uploads/")
    assert path.endswith("_sample.txt")


def test_upload_and_get_file_url(temp_storage_root):
    data = b"hello dataset"
    file_url, file_path, provider = upload_file(
        data=data,
        filename="sample.txt",
        content_type="text/plain",
        folder="kaithi-datasets/uploads",
    )

    assert provider == "local"
    assert file_path.startswith("kaithi-datasets/uploads/")
    assert file_url.startswith("file://")
    assert get_file_url(file_path) == file_url
    assert get_storage_service().exists(file_path)


def test_delete_file(temp_storage_root):
    _, file_path, _ = upload_file(
        data=b"delete me",
        filename="remove.txt",
        content_type="text/plain",
        folder="kaithi-datasets/uploads",
    )

    delete_file(file_path)
    assert not get_storage_service().exists(file_path)


def test_download_missing_file_raises(temp_storage_root):
    with pytest.raises(StorageError):
        get_storage_service().download("kaithi-datasets/uploads/missing.txt")


def test_spaces_upload_uses_private_reference(monkeypatch):
    mock_client = MagicMock()
    monkeypatch.setenv("STORAGE_BACKEND", "spaces")
    monkeypatch.setenv("DO_SPACES_KEY", "test-key")
    monkeypatch.setenv("DO_SPACES_SECRET", "test-secret")
    monkeypatch.setenv("DO_SPACES_BUCKET", "test-bucket")
    get_settings.cache_clear()
    reset_storage_service()

    with patch("backend.services.storage.boto3.client", return_value=mock_client):
        file_url, file_path, provider = upload_file(
            data=b"spaces payload",
            filename="kaithi.txt",
            content_type="text/plain",
            folder="kaithi-datasets/uploads",
        )

    assert provider == "s3"
    assert file_path.startswith("kaithi-datasets/uploads/")
    assert file_url.startswith("s3://test-bucket/")
    mock_client.put_object.assert_called_once()
    put_kwargs = mock_client.put_object.call_args.kwargs
    assert put_kwargs["Bucket"] == "test-bucket"
    assert put_kwargs["ACL"] == "private"


def test_spaces_invalid_credentials(monkeypatch):
    error = ClientError(
        {"Error": {"Code": "InvalidAccessKeyId", "Message": "bad key"}},
        "HeadBucket",
    )
    mock_client = MagicMock()
    mock_client.head_bucket.side_effect = error

    monkeypatch.setenv("STORAGE_BACKEND", "spaces")
    monkeypatch.setenv("DO_SPACES_KEY", "bad-key")
    monkeypatch.setenv("DO_SPACES_SECRET", "bad-secret")
    get_settings.cache_clear()
    reset_storage_service()

    with patch("backend.services.storage.boto3.client", return_value=mock_client):
        storage = get_storage_service()
        mock_client.list_objects_v2.side_effect = error
        with pytest.raises(StorageError, match="Invalid object storage credentials"):
            storage.check_connection()


def test_spaces_download_missing_file(monkeypatch):
    error = ClientError(
        {"Error": {"Code": "NoSuchKey", "Message": "missing"}},
        "GetObject",
    )
    mock_client = MagicMock()
    mock_client.get_object.side_effect = error

    monkeypatch.setenv("STORAGE_BACKEND", "spaces")
    monkeypatch.setenv("DO_SPACES_KEY", "test-key")
    monkeypatch.setenv("DO_SPACES_SECRET", "test-secret")
    get_settings.cache_clear()
    reset_storage_service()

    with patch("backend.services.storage.boto3.client", return_value=mock_client):
        storage = get_storage_service()
        with pytest.raises(StorageError, match="File not found"):
            storage.download("kaithi-datasets/uploads/missing.txt")
