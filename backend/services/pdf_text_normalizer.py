"""Normalize OCR and PDF text-layer output before pair extraction."""

from __future__ import annotations

import re
import unicodedata

from backend.services.pipeline.text_cleaning import clean_text

_PAGE_NUMBER = re.compile(r"^\s*\d{1,4}\s*$")
_FORM_FEED = "\f"
_OCR_ARTIFACTS = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f]")


def normalize_pdf_text(text: str) -> str:
    """Unicode NFC, strip page numbers, collapse OCR noise, preserve Indic scripts."""
    if not text:
        return ""

    text = unicodedata.normalize("NFC", text)
    text = _OCR_ARTIFACTS.sub("", text)
    text = text.replace(_FORM_FEED, "\n")

    lines: list[str] = []
    for raw_line in text.splitlines():
        line = clean_text(raw_line, drop_noise_punct=False)
        if not line:
            lines.append("")
            continue
        if _PAGE_NUMBER.match(line):
            continue
        lines.append(line)

    normalized: list[str] = []
    blank_run = 0
    for line in lines:
        if not line.strip():
            blank_run += 1
            if blank_run <= 2:
                normalized.append("")
            continue
        blank_run = 0
        normalized.append(line)

    return "\n".join(normalized).strip()
