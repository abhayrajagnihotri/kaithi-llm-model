"""Tests for combined Kaithi–Hindi file parsing."""

from __future__ import annotations

import json

from backend.services.combined_file_parser import parse_combined_upload

KAITHI = "𑂍𑂯𑂲𑂟𑂱"
HINDI = "कहानी"


def test_parse_json_object_pair():
    payload = json.dumps({"kaithi_script": KAITHI, "hindi": HINDI}, ensure_ascii=False).encode()
    result = parse_combined_upload(payload, "pair.json")
    assert result.error is None
    assert len(result.records) == 1


def test_parse_jsonl_pairs():
    line = json.dumps({"kaithi_script": KAITHI, "hindi": HINDI}, ensure_ascii=False)
    result = parse_combined_upload(f"{line}\n".encode(), "pairs.jsonl")
    assert result.error is None
    assert len(result.records) == 1


def test_parse_txt_labeled_blocks():
    text = f"Kaithi: {KAITHI}\nHindi: {HINDI}\n"
    result = parse_combined_upload(text.encode(), "pairs.txt")
    assert result.error is None
    assert len(result.records) == 1


def test_parse_txt_line_pairs():
    text = f"{KAITHI}\n{HINDI}\n"
    result = parse_combined_upload(text.encode(), "pairs.txt")
    assert result.error is None
    assert len(result.records) == 1


def test_parse_txt_delimited_line():
    text = f"{KAITHI} | {HINDI}\n"
    result = parse_combined_upload(text.encode(), "pairs.txt")
    assert result.error is None
    assert len(result.records) == 1


def test_rejects_txt_without_hindi():
    text = f"Kaithi: {KAITHI}\n"
    result = parse_combined_upload(text.encode(), "kaithi-only.txt")
    assert result.error is not None
    assert "Hindi" in result.error


def test_rejects_txt_without_kaithi():
    text = f"Hindi: {HINDI}\n"
    result = parse_combined_upload(text.encode(), "hindi-only.txt")
    assert result.error is not None
    assert "Kaithi" in result.error


def test_parse_pdf_with_text_layer(monkeypatch):
    text = f"Kaithi: {KAITHI}\nHindi: {HINDI}\n"

    def fake_extract(_data: bytes):
        return text, "text"

    monkeypatch.setattr(
        "backend.services.pdf_extraction.extract_pdf_content",
        fake_extract,
    )

    result = parse_combined_upload(b"%PDF-1.4 fake", "pairs.pdf")
    assert result.error is None
    assert result.extraction_method == "text"
    assert len(result.records) == 1


def test_parse_pdf_with_ocr_fallback(monkeypatch):
    text = f"{KAITHI}\n{HINDI}\n"

    def fake_extract(_data: bytes):
        return text, "ocr"

    monkeypatch.setattr(
        "backend.services.pdf_extraction.extract_pdf_content",
        fake_extract,
    )

    result = parse_combined_upload(b"%PDF-1.4 fake", "scan.pdf")
    assert result.error is None
    assert result.extraction_method == "ocr"


def test_pdf_missing_both_scripts(monkeypatch):
    monkeypatch.setattr(
        "backend.services.pdf_extraction.extract_pdf_content",
        lambda _data: ("hello world", "text"),
    )
    result = parse_combined_upload(b"%PDF-1.4 fake", "empty.pdf")
    assert result.error is not None
    assert "Kaithi" in result.error or "Hindi" in result.error
