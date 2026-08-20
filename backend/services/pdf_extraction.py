"""Extract text from PDF uploads — delegates to modular PdfProcessingPipeline."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from backend.services.pdf.pipeline import PdfProcessingPipeline
from backend.services.pdf.ocr.base import OcrDocumentResult

logger = logging.getLogger(__name__)

_pipeline = PdfProcessingPipeline()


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
    ocr_result: OcrDocumentResult | None = None
    records: tuple[dict, ...] = ()
    validation_error: str | None = None
    page_images: tuple[tuple[int, bytes], ...] = ()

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
    return PdfProcessingPipeline._extract_text_layer(data)


def extract_pdf_content(data: bytes) -> tuple[str, str]:
    """Backward-compatible API — returns ``(text, method)``."""
    result = extract_pdf_for_dataset(data)
    return result.text, result.method


def extract_pdf_for_dataset(data: bytes, *, dataset_id: str | None = None) -> PdfExtractionResult:
    """Full PDF pipeline: analyze → text layer or OCR → normalize → extract → validate."""
    pipeline_result = _pipeline.process(data, dataset_id=dataset_id)
    ocr_result = pipeline_result.ocr_result
    return PdfExtractionResult(
        text=pipeline_result.text,
        method=pipeline_result.method,
        pdf_type=pipeline_result.pdf_type,
        page_count=pipeline_result.page_count,
        ocr_confidence_avg=pipeline_result.ocr_confidence_avg,
        processing_stage=pipeline_result.processing_stage,
        ocr_status=pipeline_result.ocr_status,
        analysis_reason=pipeline_result.analysis_reason,
        ocr_result=ocr_result,
        records=pipeline_result.records,
        validation_error=pipeline_result.validation_error,
        page_images=pipeline_result.page_images,
    )
