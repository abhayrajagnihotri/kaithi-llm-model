"""Text normalization service for PDF and OCR output."""

from __future__ import annotations

from backend.services.pdf_text_normalizer import normalize_pdf_text


class TextNormalizerService:
    """Unicode NFC, noise removal, spacing fixes — preserves Kaithi and Hindi."""

    def normalize(self, text: str) -> str:
        return normalize_pdf_text(text)
