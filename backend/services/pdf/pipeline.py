"""Production PDF processing pipeline — analyze, OCR, normalize, extract, validate."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from backend.services.pdf.analyzer import PdfAnalyzerService
from backend.services.pdf.events import (
    OCR_COMPLETED,
    OCR_FAILED,
    OCR_STARTED,
    PDF_ANALYSIS_COMPLETED,
    PDF_ANALYSIS_STARTED,
    PAIR_EXTRACTION_COMPLETED,
    PAIR_EXTRACTION_STARTED,
    log_pdf_event,
)
from backend.services.pdf.normalizer import TextNormalizerService
from backend.services.pdf.ocr import get_ocr_engine
from backend.services.pdf.ocr.base import OcrDocumentResult
from backend.services.pdf.pair_extraction import PairExtractionService
from backend.services.pdf.stages import ProcessingStage
from backend.services.pdf.to_image import PdfToImageService
from backend.services.pdf.validation import PdfDatasetValidator
from backend.services.script_detection import contains_hindi, contains_kaithi

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PdfPipelineResult:
    text: str
    method: str
    pdf_type: str
    page_count: int
    ocr_confidence_avg: float | None
    processing_stage: str
    ocr_status: str
    analysis_reason: str
    records: tuple[dict, ...] = ()
    validation_error: str | None = None
    pair_extraction_strategy: str | None = None
    page_images: tuple[tuple[int, bytes], ...] = ()
    ocr_result: OcrDocumentResult | None = None
    validation_metadata: dict = field(default_factory=dict)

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
        if self.pair_extraction_strategy:
            payload["pair_extraction_strategy"] = self.pair_extraction_strategy
        if self.validation_metadata:
            payload.update(self.validation_metadata)
        if self.ocr_result is not None:
            payload.update(self.ocr_result.to_metadata())
        if self.records:
            payload["extracted_pairs_count"] = len(self.records)
            payload["extracted_text"] = self.text
        return payload


class PdfProcessingPipeline:
    """Orchestrate modular PDF services for dataset upload processing."""

    def __init__(
        self,
        *,
        analyzer: PdfAnalyzerService | None = None,
        to_image: PdfToImageService | None = None,
        normalizer: TextNormalizerService | None = None,
        pair_extractor: PairExtractionService | None = None,
        validator: PdfDatasetValidator | None = None,
    ) -> None:
        self._analyzer = analyzer or PdfAnalyzerService()
        self._to_image = to_image or PdfToImageService()
        self._normalizer = normalizer or TextNormalizerService()
        self._pair_extractor = pair_extractor or PairExtractionService()
        self._validator = validator or PdfDatasetValidator()

    def process(
        self,
        data: bytes,
        *,
        dataset_id: str | None = None,
        max_ocr_attempts: int = 2,
    ) -> PdfPipelineResult:
        log_pdf_event(PDF_ANALYSIS_STARTED, dataset_id=dataset_id)
        text_layer, page_count = self._extract_text_layer(data)
        analysis = self._analyzer.analyze_text_layer(text_layer, page_count=page_count)
        log_pdf_event(
            PDF_ANALYSIS_COMPLETED,
            dataset_id=dataset_id,
            pdf_type=analysis.pdf_type.value,
            needs_ocr=analysis.needs_ocr,
            reason=analysis.reason,
        )

        page_image_tuples: tuple[tuple[int, bytes], ...] = ()
        ocr_result: OcrDocumentResult | None = None
        method = "text"
        ocr_status = "skipped"
        ocr_confidence: float | None = None

        if not analysis.needs_ocr:
            normalized = self._normalizer.normalize(text_layer)
            stage = ProcessingStage.EXTRACTING_DATA.value
        else:
            log_pdf_event(OCR_STARTED, dataset_id=dataset_id, pages=page_count)
            stage = ProcessingStage.OCR_PROCESSING.value
            rendered_pages, _ = self._to_image.render_pages(data)
            page_image_tuples = tuple((p.page_index, p.png_bytes) for p in rendered_pages)

            engine = get_ocr_engine()
            ocr_result = None
            last_error: Exception | None = None
            for attempt in range(1, max_ocr_attempts + 1):
                try:
                    ocr_result = engine.ocr_document(data)
                    if ocr_result.combined_text.strip():
                        break
                except Exception as exc:
                    last_error = exc
                    logger.warning(
                        "OCR attempt %d/%d failed for dataset %s: %s",
                        attempt,
                        max_ocr_attempts,
                        dataset_id,
                        exc,
                    )
            if ocr_result is None:
                log_pdf_event(OCR_FAILED, dataset_id=dataset_id, error=str(last_error))
                raise RuntimeError(f"OCR failed after {max_ocr_attempts} attempts.") from last_error

            normalized = self._normalizer.normalize(ocr_result.combined_text)
            method = ocr_result.method
            ocr_confidence = ocr_result.average_confidence
            ocr_status = "completed" if normalized.strip() else "failed"

            if not normalized.strip() and text_layer.strip():
                normalized = self._normalizer.normalize(text_layer)
                method = "hybrid"
                ocr_status = "partial"
            elif normalized.strip():
                method = ocr_result.method if method != "hybrid" else "hybrid"

            log_pdf_event(
                OCR_COMPLETED,
                dataset_id=dataset_id,
                method=method,
                confidence=round(ocr_confidence or 0.0, 4),
                chars=len(normalized),
            )

        pdf_type = analysis.pdf_type.value
        if method == "hybrid":
            pdf_type = "hybrid"
        elif method == "ocr" and normalized.strip():
            pdf_type = "scanned"

        log_pdf_event(PAIR_EXTRACTION_STARTED, dataset_id=dataset_id)
        stage = ProcessingStage.EXTRACTING_DATA.value
        pair_result = self._pair_extractor.extract(normalized)
        records = list(pair_result.records)
        log_pdf_event(
            PAIR_EXTRACTION_COMPLETED,
            dataset_id=dataset_id,
            strategy=pair_result.strategy,
            pairs=len(records),
        )

        stage = ProcessingStage.VALIDATING_DATASET.value
        validation = self._validator.validate(
            records,
            raw_text=normalized,
            extraction_method=method,
            ocr_confidence=ocr_confidence,
            pdf_type=pdf_type,
            analysis_reason=analysis.reason,
        )

        validation_metadata = {
            "valid_pairs_count": validation.valid_pairs,
            "kaithi_char_count": validation.kaithi_chars,
            "hindi_char_count": validation.hindi_chars,
            "duplicate_pairs_removed": validation.duplicate_count,
        }
        if validation.average_confidence is not None:
            validation_metadata["pair_confidence_avg"] = round(validation.average_confidence, 4)

        if normalized.strip() and contains_kaithi(normalized) and contains_hindi(normalized) and validation.valid:
            stage = ProcessingStage.TRAINING_READY.value

        return PdfPipelineResult(
            text=normalized,
            method=method,
            pdf_type=pdf_type,
            page_count=page_count,
            ocr_confidence_avg=ocr_confidence,
            processing_stage=stage,
            ocr_status=ocr_status,
            analysis_reason=analysis.reason,
            records=tuple(records) if validation.valid else (),
            validation_error=validation.error,
            pair_extraction_strategy=pair_result.strategy,
            page_images=page_image_tuples,
            ocr_result=ocr_result,
            validation_metadata=validation_metadata,
        )

    @staticmethod
    def _extract_text_layer(data: bytes) -> tuple[str, int]:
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
