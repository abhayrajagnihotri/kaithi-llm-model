"""Tests for modular PDF validation and pipeline services."""

from __future__ import annotations

from backend.services.pdf.validation import PdfDatasetValidator

KAITHI = "𑂍𑂯𑂲𑂟𑂱"
HINDI = "कहानी"


def test_validator_detects_scanned_pdf_without_text():
    validator = PdfDatasetValidator()
    result = validator.validate(
        [],
        raw_text="",
        extraction_method="text",
        pdf_type="scanned",
        analysis_reason="no_text_layer",
    )
    assert not result.valid
    assert "Scanned document detected" in (result.error or "")


def test_validator_ocr_no_pairs():
    validator = PdfDatasetValidator()
    result = validator.validate(
        [],
        raw_text="hello world",
        extraction_method="ocr",
        ocr_confidence=0.5,
    )
    assert not result.valid
    assert result.error == "OCR completed but no Kaithi-Hindi pairs detected."


def test_validator_accepts_valid_pairs():
    validator = PdfDatasetValidator()
    records = [{"kaithi_script": KAITHI, "hindi": HINDI}]
    result = validator.validate(
        records,
        raw_text=f"{KAITHI}\n{HINDI}",
        extraction_method="ocr",
        ocr_confidence=0.8,
    )
    assert result.valid
    assert result.valid_pairs == 1


def test_validator_removes_duplicate_pairs():
    validator = PdfDatasetValidator()
    records = [
        {"kaithi_script": KAITHI, "hindi": HINDI},
        {"kaithi_script": KAITHI, "hindi": HINDI},
    ]
    result = validator.validate(
        records,
        raw_text=f"{KAITHI}\n{HINDI}",
        extraction_method="text",
    )
    assert result.valid
    assert result.valid_pairs == 1
    assert result.duplicate_count == 1
