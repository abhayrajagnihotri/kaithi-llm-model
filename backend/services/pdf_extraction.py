"""Extract text from PDF uploads — analyzer, text layer, and OCR pipeline."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from backend.services.pdf_analyzer import PdfType, analyze_pdf_text_layer
from backend.services.pdf_ocr_pipeline import PdfOcrResult, ocr_pdf_bytes
from backend.services.pdf_text_normalizer import normalize_pdf_text
from backend.services.script_detection import contains_hindi, contains_kaithi

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PdfExtractionResult:
    text: str
    method: str
    pdf_type: str
    page_count: int
    ocr_confidence_avg: float | None
    processing_stage: str
    ocr_status: str
    analysis_reason: str
    ocr_result: PdfOcrResult | None = None

    def to_metadata(self) -> dict:
        payload = {
            "pdf_type": self.pdf_type,
            "pdf_extraction_method": self.method,
            "pdf_page_count": self.page_count,
            "processing_stage": self.processing_stage,
            "ocr_status": self.ocr_status,
            "pdf_analysis_reason": self.analysis_reason,
        }
        if self.ocr_confidence_avg is not None:
            payload["ocr_confidence_avg"] = round(self.ocr_confidence_avg, 4)
        if self.ocr_result is not None:
            payload.update(self.ocr_result.to_metadata())
        return payload


def extract_pdf_text_layer(data: bytes) -> tuple[str, int]:
    import fitz

    doc = fitz.open(stream=data, filetype="pdf")
    try:
        parts: list[str] = []
        for page in doc:
            page_text = page.get_text("text").strip()
            if page_text:
                parts.append(page_text)
        return "\n\n".join(parts), doc.page_count
    finally:
        doc.close()


def extract_pdf_content(data: bytes) -> tuple[str, str]:
    """Backward-compatible API — returns ``(text, method)``."""
    result = extract_pdf_for_dataset(data)
    return result.text, result.method


def extract_pdf_for_dataset(data: bytes) -> PdfExtractionResult:
    """Full PDF pipeline: analyze → text layer or OCR → normalize."""
    text_layer, page_count = extract_pdf_text_layer(data)
    analysis = analyze_pdf_text_layer(text_layer, page_count=page_count)

    logger.info(
        "PDF analysis pages=%d type=%s needs_ocr=%s reason=%s kaithi=%d hindi=%d",
        page_count,
        analysis.pdf_type.value,
        analysis.needs_ocr,
        analysis.reason,
        analysis.kaithi_chars,
        analysis.hindi_chars,
    )

    if not analysis.needs_ocr:
        normalized = normalize_pdf_text(text_layer)
        return PdfExtractionResult(
            text=normalized,
            method="text",
            pdf_type=analysis.pdf_type.value,
            page_count=page_count,
            ocr_confidence_avg=None,
            processing_stage="EXTRACTING_TEXT",
            ocr_status="skipped",
            analysis_reason=analysis.reason,
        )

    logger.info("PDF requires OCR (reason=%s)", analysis.reason)
    ocr_result = ocr_pdf_bytes(data)
    normalized = normalize_pdf_text(ocr_result.combined_text)

    if not normalized.strip() and text_layer.strip():
        normalized = normalize_pdf_text(text_layer)
        method = "hybrid"
        ocr_status = "partial"
    else:
        method = ocr_result.method
        ocr_status = "completed" if normalized.strip() else "failed"

    pdf_type = analysis.pdf_type.value
    if method == "hybrid":
        pdf_type = PdfType.HYBRID.value
    elif method == "ocr" and normalized.strip():
        pdf_type = PdfType.SCANNED.value

    stage = "RUNNING_OCR" if method in {"ocr", "hybrid"} else "EXTRACTING_TEXT"
    if normalized.strip() and contains_kaithi(normalized) and contains_hindi(normalized):
        stage = "GENERATING_DATASET"

    return PdfExtractionResult(
        text=normalized,
        method=method,
        pdf_type=pdf_type,
        page_count=page_count,
        ocr_confidence_avg=ocr_result.average_confidence if ocr_result.pages else None,
        processing_stage=stage,
        ocr_status=ocr_status,
        analysis_reason=analysis.reason,
        ocr_result=ocr_result,
    )
