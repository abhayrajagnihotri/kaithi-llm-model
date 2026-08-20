"""Tests for PDF analysis and extraction routing."""

from __future__ import annotations

from backend.services.pdf_analyzer import PdfType, analyze_pdf_text_layer

KAITHI = "𑂍𑂯𑂲𑂟𑂱"
HINDI = "कहानी"


def test_analyze_valid_text_pdf():
    text = f"Kaithi: {KAITHI}\nHindi: {HINDI}\n"
    analysis = analyze_pdf_text_layer(text, page_count=2)
    assert analysis.pdf_type == PdfType.TEXT
    assert analysis.needs_ocr is False


def test_analyze_junk_text_layer_forces_ocr():
    analysis = analyze_pdf_text_layer("1\n2\n3\nPage 4\nhello world", page_count=1)
    assert analysis.needs_ocr is True
    assert analysis.reason == "text_layer_without_indic_scripts"


def test_analyze_empty_text_layer_is_scanned():
    analysis = analyze_pdf_text_layer("", page_count=5)
    assert analysis.pdf_type == PdfType.SCANNED
    assert analysis.needs_ocr is True


def test_analyze_partial_scripts_is_hybrid():
    text = f"Kaithi section only with enough length {KAITHI} {KAITHI} {KAITHI}"
    analysis = analyze_pdf_text_layer(text, page_count=1)
    assert analysis.pdf_type == PdfType.HYBRID
    assert analysis.needs_ocr is True
