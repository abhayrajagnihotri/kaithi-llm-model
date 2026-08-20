"""Tests for PDF text normalization and pair parsing."""

from __future__ import annotations

from backend.services.pair_parsers import parse_pdf_content, parse_vertical_page_pairs
from backend.services.pdf_text_normalizer import normalize_pdf_text

KAITHI = "𑂍𑂯𑂲𑂟𑂱"
HINDI = "कहानी"


def test_normalize_pdf_text_strips_page_numbers():
    raw = f"{KAITHI}\n42\n{HINDI}\n"
    normalized = normalize_pdf_text(raw)
    assert "42" not in normalized.splitlines()
    assert KAITHI in normalized
    assert HINDI in normalized


def test_parse_vertical_page_pairs():
    text = f"{KAITHI}\n{HINDI}\n\n{KAITHI}\n{HINDI}\n"
    records = parse_vertical_page_pairs(text)
    assert len(records) == 2


def test_parse_pdf_content_prefers_labeled_blocks():
    text = f"Kaithi: {KAITHI}\nHindi: {HINDI}\n"
    records = parse_pdf_content(text)
    assert len(records) == 1
