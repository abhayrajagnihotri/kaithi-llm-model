"""Per-page OCR for scanned PDF uploads — backward-compatible facade."""

from __future__ import annotations

from backend.services.pdf.ocr import get_ocr_engine
from backend.services.pdf.ocr.base import OcrDocumentResult, OcrPageResult, PageOcrResult
from backend.services.pdf.ocr.trocr_tesseract import TrocrTesseractOcrEngine, tesseract_available

# Re-export for existing imports
PdfOcrResult = OcrDocumentResult
PageOcrResult = OcrPageResult


def ocr_pdf_bytes(data: bytes) -> OcrDocumentResult:
    return get_ocr_engine().ocr_document(data)


__all__ = [
    "PdfOcrResult",
    "PageOcrResult",
    "ocr_pdf_bytes",
    "tesseract_available",
    "TrocrTesseractOcrEngine",
]
