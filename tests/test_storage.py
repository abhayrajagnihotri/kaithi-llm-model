"""Storage service tests."""

from __future__ import annotations

import pytest

from backend.services.storage import (
    StorageError,
    delete_file,
    get_file_url,
    get_storage_service,
    upload_file,
)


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
