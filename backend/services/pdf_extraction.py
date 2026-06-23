"""Extract text from PDF uploads — text layer first, OCR fallback."""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)


def extract_pdf_text_layer(data: bytes) -> str:
    import fitz

    doc = fitz.open(stream=data, filetype="pdf")
    try:
        parts: list[str] = []
        for page in doc:
            page_text = page.get_text("text").strip()
            if page_text:
                parts.append(page_text)
        return "\n\n".join(parts)
    finally:
        doc.close()


def ocr_pdf_bytes(data: bytes) -> str:
    import fitz

    from src.ocr.inference.predict import OCRPredictor

    predictor = OCRPredictor()
    predictor.load_components()

    doc = fitz.open(stream=data, filetype="pdf")
    parts: list[str] = []
    try:
        for page in doc:
            pix = page.get_pixmap(dpi=200)
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                tmp_path = Path(tmp.name)
            try:
                pix.save(str(tmp_path))
                text = predictor.predict(tmp_path).strip()
                if text:
                    parts.append(text)
            finally:
                tmp_path.unlink(missing_ok=True)
    finally:
        doc.close()

    return "\n\n".join(parts)


def extract_pdf_content(data: bytes) -> tuple[str, str]:
    """Return ``(extracted_text, method)`` where *method* is ``text`` or ``ocr``."""
    text_layer = extract_pdf_text_layer(data)
    if text_layer.strip():
        logger.info("PDF text extracted from embedded text layer (%d chars)", len(text_layer))
        return text_layer, "text"

    logger.info("PDF has no text layer — running OCR")
    ocr_text = ocr_pdf_bytes(data)
    return ocr_text, "ocr"
