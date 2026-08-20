"""Validation rule tests."""

from __future__ import annotations

import pytest

from tests.conftest import make_png_bytes
from backend.services.validation import (
    compute_content_hash,
    validate_dataset_file,
    validate_upload_request,
)


def test_successful_text_upload_validation():
    data = b"Kaithi sample text"
    result = validate_upload_request(
        filename="sample.txt",
        content_type="text/plain",
        data=data,
        max_bytes=1024 * 1024,
    )
    assert result.valid is True


def test_invalid_extension_rejected():
    result = validate_upload_request(
        filename="malware.exe",
        content_type="application/octet-stream",
        data=b"binary",
        max_bytes=1024,
    )
    assert result.valid is False
    assert result.error is not None


def test_empty_text_rejected():
    result = validate_upload_request(
        filename="empty.txt",
        content_type="text/plain",
        data=b"   ",
        max_bytes=1024,
    )
    assert result.valid is False


def test_duplicate_detection():
    data = b"duplicate-content"
    content_hash = compute_content_hash(data)
    result = validate_dataset_file(
        data=data,
        filename="sample.txt",
        content_type="text/plain",
        existing_hashes={content_hash},
    )
    assert result.passed is False
    assert any("Duplicate" in error for error in result.errors)


def test_corrupted_image_rejected():
    result = validate_dataset_file(
        data=b"not-an-image",
        filename="broken.png",
        content_type="image/png",
        existing_hashes=set(),
    )
    assert result.passed is False
    assert result.score == 0.0


def test_valid_image_passes():
    data = make_png_bytes()
    result = validate_dataset_file(
        data=data,
        filename="page.png",
        content_type="image/png",
        existing_hashes=set(),
    )
    assert result.passed is True
    assert result.score > 0
