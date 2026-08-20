"""Classify PDF uploads as text-based, scanned, or hybrid."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum

from backend.services.script_detection import contains_hindi, contains_kaithi, script_counts

logger = logging.getLogger(__name__)

# Text layers with fewer meaningful chars are treated as empty/scanned.
_MIN_TEXT_LAYER_CHARS = 20
# Require at least this many Kaithi or Hindi chars to trust the text layer.
_MIN_SCRIPT_CHARS = 2


class PdfType(str, Enum):
    TEXT = "text"
    SCANNED = "scanned"
    HYBRID = "hybrid"


@dataclass(frozen=True)
class PdfAnalysis:
    page_count: int
    pdf_type: PdfType
    has_text_layer: bool
    text_layer_chars: int
    kaithi_chars: int
    hindi_chars: int
    needs_ocr: bool
    reason: str


def analyze_pdf_text_layer(text_layer: str, *, page_count: int) -> PdfAnalysis:
    """Decide whether embedded PDF text is usable or OCR is required."""
    stripped = (text_layer or "").strip()
    char_count = len(stripped)
    kaithi, hindi = script_counts(stripped)
    has_text = char_count >= _MIN_TEXT_LAYER_CHARS
    has_scripts = kaithi >= _MIN_SCRIPT_CHARS and hindi >= _MIN_SCRIPT_CHARS

    if not has_text:
        return PdfAnalysis(
            page_count=page_count,
            pdf_type=PdfType.SCANNED,
            has_text_layer=False,
            text_layer_chars=char_count,
            kaithi_chars=kaithi,
            hindi_chars=hindi,
            needs_ocr=True,
            reason="no_text_layer",
        )

    if not contains_kaithi(stripped) and not contains_hindi(stripped):
        return PdfAnalysis(
            page_count=page_count,
            pdf_type=PdfType.SCANNED,
            has_text_layer=True,
            text_layer_chars=char_count,
            kaithi_chars=kaithi,
            hindi_chars=hindi,
            needs_ocr=True,
            reason="text_layer_without_indic_scripts",
        )

    if not has_scripts:
        pdf_type = PdfType.HYBRID
        needs_ocr = True
        reason = "incomplete_script_coverage"
    else:
        pdf_type = PdfType.TEXT
        needs_ocr = False
        reason = "text_layer_valid"

    return PdfAnalysis(
        page_count=page_count,
        pdf_type=pdf_type,
        has_text_layer=True,
        text_layer_chars=char_count,
        kaithi_chars=kaithi,
        hindi_chars=hindi,
        needs_ocr=needs_ocr,
        reason=reason,
    )
