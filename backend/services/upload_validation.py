"""Upload-mode validation for Kaithi–Hindi dataset collection."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from fastapi import UploadFile


class UploadMode(str, Enum):
    SEPARATE = "separate"
    COMBINED = "combined"


class UploadSource(str, Enum):
    SEPARATE_KAITHI_HINDI = "separate_kaithi_hindi"
    COMBINED_KAITHI_HINDI = "combined_kaithi_hindi"


@dataclass(frozen=True)
class UploadInputValidation:
    valid: bool
    error: str | None = None


def _has_upload(file: UploadFile | None) -> bool:
    return file is not None and bool((file.filename or "").strip())


def parse_upload_mode(value: str | None) -> UploadMode:
    normalized = (value or UploadMode.SEPARATE.value).strip().lower()
    try:
        return UploadMode(normalized)
    except ValueError:
        return UploadMode.SEPARATE


def validate_upload_inputs(
    upload_mode: UploadMode,
    *,
    file: UploadFile | None,
    hindi_file: UploadFile | None,
    kaithi_text: str | None,
    hindi_text: str | None,
) -> UploadInputValidation:
    """Validate form fields according to the selected upload workflow."""
    if upload_mode is UploadMode.COMBINED:
        if not _has_upload(file):
            return UploadInputValidation(
                False,
                "Upload a combined Kaithi + Hindi file.",
            )
        return UploadInputValidation(True)

    has_kaithi = _has_upload(file) or bool((kaithi_text or "").strip())
    has_hindi = bool((hindi_text or "").strip()) or _has_upload(hindi_file)

    if not has_kaithi:
        return UploadInputValidation(
            False,
            "Provide Kaithi script or Kaithi text.",
        )
    if not has_hindi:
        return UploadInputValidation(
            False,
            "Provide Hindi text or a Hindi file.",
        )
    return UploadInputValidation(True)
