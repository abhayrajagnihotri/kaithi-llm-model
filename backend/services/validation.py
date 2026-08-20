"""Dataset validation rules."""

from __future__ import annotations

import hashlib
import io
import json
import logging
import mimetypes
from dataclasses import dataclass

from PIL import Image, UnidentifiedImageError

logger = logging.getLogger(__name__)

ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tiff", ".tif"}
ALLOWED_TEXT_EXTENSIONS = {".txt", ".json", ".jsonl"}
ALLOWED_COMBINED_EXTENSIONS = {".txt", ".json", ".jsonl", ".pdf"}
ALLOWED_EXTENSIONS = ALLOWED_IMAGE_EXTENSIONS | ALLOWED_TEXT_EXTENSIONS

ALLOWED_IMAGE_TYPES = {
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/tiff",
}
ALLOWED_TEXT_TYPES = {
    "text/plain",
    "application/json",
    "application/x-ndjson",
    "text/json",
}
ALLOWED_PDF_TYPES = {"application/pdf"}
ALLOWED_MIME_TYPES = ALLOWED_IMAGE_TYPES | ALLOWED_TEXT_TYPES | ALLOWED_PDF_TYPES

EXTENSION_TO_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".tiff": "image/tiff",
    ".tif": "image/tiff",
    ".txt": "text/plain",
    ".json": "application/json",
    ".jsonl": "application/x-ndjson",
    ".pdf": "application/pdf",
}


def allowed_extensions_for_upload(upload_mode: str | None = None) -> set[str]:
    if (upload_mode or "").strip().lower() == "combined":
        return set(ALLOWED_COMBINED_EXTENSIONS)
    return ALLOWED_EXTENSIONS

MIN_IMAGE_WIDTH = 32
MIN_IMAGE_HEIGHT = 32
MIN_TEXT_BYTES = 1
TRAINING_INSTRUCTION = "Convert Kaithi to Hindi"


@dataclass(frozen=True)
class ValidationResult:
    passed: bool
    score: float
    content_hash: str
    errors: tuple[str, ...]


@dataclass(frozen=True)
class UploadValidationResult:
    valid: bool
    error: str | None = None


def compute_content_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_extension(filename: str) -> str:
    if "." not in filename:
        return ""
    return f".{filename.rsplit('.', 1)[-1].lower()}"


def normalize_content_type(content_type: str | None, filename: str) -> str:
    if content_type and content_type != "application/octet-stream":
        return content_type.split(";")[0].strip().lower()
    guessed, _ = mimetypes.guess_type(filename)
    if guessed:
        return guessed.lower()
    return EXTENSION_TO_MIME.get(file_extension(filename), "application/octet-stream")


def validate_upload_request(
    *,
    filename: str,
    content_type: str | None,
    data: bytes,
    max_bytes: int,
    upload_mode: str | None = None,
) -> UploadValidationResult:
    """Fast validation at upload time before storage write."""
    if not data:
        return UploadValidationResult(False, "File is empty.")

    if len(data) > max_bytes:
        return UploadValidationResult(False, f"File exceeds {max_bytes // (1024 * 1024)} MB limit.")

    ext = file_extension(filename)
    allowed = allowed_extensions_for_upload(upload_mode)
    if ext not in allowed:
        if (upload_mode or "").strip().lower() == "combined":
            return UploadValidationResult(
                False,
                "Unsupported combined file format. Allowed: JSON, JSONL, TXT, PDF.",
            )
        return UploadValidationResult(
            False,
            "Unsupported file extension. Allowed: png, jpg, jpeg, tiff, txt, json, jsonl.",
        )

    normalized_type = normalize_content_type(content_type, filename)
    expected_type = EXTENSION_TO_MIME.get(ext)
    if expected_type and normalized_type not in ALLOWED_MIME_TYPES:
        normalized_type = expected_type

    if normalized_type not in ALLOWED_MIME_TYPES:
        return UploadValidationResult(False, f"Unsupported MIME type: {normalized_type}")

    if ext in ALLOWED_IMAGE_EXTENSIONS:
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.verify()
        except (UnidentifiedImageError, OSError) as exc:
            return UploadValidationResult(False, f"Corrupted or invalid image file: {exc}")

    if ext == ".pdf":
        if not data.startswith(b"%PDF"):
            return UploadValidationResult(False, "Invalid or corrupted PDF file.")

    if ext in ALLOWED_TEXT_EXTENSIONS:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            return UploadValidationResult(False, "Text file must be valid UTF-8.")
        if not text.strip():
            return UploadValidationResult(False, "Text file is empty.")

    return UploadValidationResult(True)


def validate_dataset_file(
    *,
    data: bytes,
    filename: str,
    content_type: str,
    existing_hashes: set[str],
) -> ValidationResult:
    """Run automatic validation checks on an uploaded file."""
    errors: list[str] = []
    score = 1.0
    content_hash = compute_content_hash(data)

    if not data:
        errors.append("File is empty.")
        return ValidationResult(False, 0.0, content_hash, tuple(errors))

    ext = file_extension(filename)
    normalized_type = normalize_content_type(content_type, filename)
    allowed = ALLOWED_EXTENSIONS | ALLOWED_COMBINED_EXTENSIONS

    if ext not in allowed:
        errors.append(f"Unsupported format extension: {ext or 'none'}")
    if normalized_type not in ALLOWED_MIME_TYPES and ext not in allowed:
        errors.append(f"Unsupported MIME type: {normalized_type}")

    if content_hash in existing_hashes:
        errors.append("Duplicate file detected (identical content already uploaded).")
        score -= 0.5

    if ext in ALLOWED_IMAGE_EXTENSIONS:
        image_errors, image_score = _validate_image(data)
        errors.extend(image_errors)
        score = min(score, image_score)
    elif ext in ALLOWED_TEXT_EXTENSIONS:
        text_errors, text_score = _validate_text(data, ext)
        errors.extend(text_errors)
        score = min(score, text_score)
    elif ext == ".pdf":
        if not data.startswith(b"%PDF"):
            errors.append("Invalid or corrupted PDF file.")
            score = 0.0

    passed = len(errors) == 0
    final_score = round(max(0.0, score), 3) if passed else 0.0
    logger.info(
        "Validation %s for '%s' (score=%.2f, errors=%d)",
        "passed" if passed else "failed",
        filename,
        final_score,
        len(errors),
    )
    return ValidationResult(passed, final_score, content_hash, tuple(errors))


def _validate_image(data: bytes) -> tuple[list[str], float]:
    errors: list[str] = []
    score = 1.0
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.load()
            width, height = img.size
            if width < MIN_IMAGE_WIDTH or height < MIN_IMAGE_HEIGHT:
                errors.append(
                    f"Image too small ({width}x{height}). Minimum {MIN_IMAGE_WIDTH}x{MIN_IMAGE_HEIGHT}."
                )
                score -= 0.3
            if _is_mostly_blank(img):
                errors.append("Image appears blank or low-contrast.")
                score -= 0.4
    except UnidentifiedImageError:
        errors.append("Corrupted image: file is not a valid image.")
        score = 0.0
    except OSError as exc:
        errors.append(f"Corrupted image: integrity check failed ({exc}).")
        score = 0.0
    return errors, score


def _validate_text(data: bytes, ext: str) -> tuple[list[str], float]:
    errors: list[str] = []
    if len(data) < MIN_TEXT_BYTES:
        errors.append("Text file is empty.")
        return errors, 0.0
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        errors.append("Text file must be valid UTF-8.")
        return errors, 0.0
    if not text.strip():
        errors.append("Text file contains only whitespace.")
        return errors, 0.0

    if ext == ".json":
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON file: {exc}")
            return errors, 0.0

    if ext == ".jsonl":
        valid_lines = 0
        for line_no, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                json.loads(stripped)
                valid_lines += 1
            except json.JSONDecodeError as exc:
                errors.append(f"Invalid JSONL at line {line_no}: {exc}")
                return errors, 0.0
        if valid_lines == 0:
            errors.append("JSONL file contains no valid records.")
            return errors, 0.0

    return errors, 1.0


def _is_mostly_blank(img: Image.Image) -> bool:
    gray = img.convert("L")
    extrema = gray.getextrema()
    if extrema[1] - extrema[0] < 10:
        return True
    histogram = gray.histogram()
    total = sum(histogram) or 1
    white_ratio = sum(histogram[240:]) / total
    return white_ratio > 0.98
