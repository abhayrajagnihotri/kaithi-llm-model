"""OCR engine factory — select backend via OCR_ENGINE env var."""

from __future__ import annotations

import os

from backend.services.pdf.ocr.base import OcrEngine
from backend.services.pdf.ocr.trocr_tesseract import TrocrTesseractOcrEngine

_engine: OcrEngine | None = None


def get_ocr_engine() -> OcrEngine:
    global _engine
    if _engine is not None:
        return _engine

    engine_name = os.getenv("OCR_ENGINE", "trocr+tesseract").strip().lower()
    if engine_name in {"trocr+tesseract", "trocr", "default"}:
        _engine = TrocrTesseractOcrEngine()
    else:
        # Future: paddleocr, easyocr — fall back to production default for now.
        _engine = TrocrTesseractOcrEngine()
    return _engine


def reset_ocr_engine() -> None:
    global _engine
    _engine = None
