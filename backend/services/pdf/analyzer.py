"""PDF analyzer service — classify text-based vs scanned documents."""

from __future__ import annotations

from backend.services.pdf_analyzer import PdfAnalysis, PdfType, analyze_pdf_text_layer


class PdfAnalyzerService:
    """Detect whether a PDF has a usable text layer or requires OCR."""

    def analyze_text_layer(self, text_layer: str, *, page_count: int) -> PdfAnalysis:
        return analyze_pdf_text_layer(text_layer, page_count=page_count)

    @staticmethod
    def pdf_type_label(pdf_type: PdfType | str) -> str:
        value = pdf_type.value if isinstance(pdf_type, PdfType) else str(pdf_type)
        return value
