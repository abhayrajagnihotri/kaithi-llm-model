"""OCR engine abstraction — swap TrOCR, Tesseract, PaddleOCR, or EasyOCR."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass(frozen=True)
class OcrRegionResult:
    label: str
    text: str
    confidence: float
    engine: str


@dataclass
class OcrPageResult:
    page_index: int
    text: str
    method: str
    regions: list[OcrRegionResult] = field(default_factory=list)
    kaithi_confidence: float = 0.0
    hindi_confidence: float = 0.0

    @property
    def average_confidence(self) -> float:
        scores = [r.confidence for r in self.regions if r.confidence > 0]
        if scores:
            return sum(scores) / len(scores)
        values = [s for s in (self.kaithi_confidence, self.hindi_confidence) if s > 0]
        return sum(values) / len(values) if values else 0.0


@dataclass
class OcrDocumentResult:
    pages: list[OcrPageResult] = field(default_factory=list)
    combined_text: str = ""
    method: str = "ocr"
    average_confidence: float = 0.0
    engine_name: str = "unknown"

    def to_metadata(self) -> dict:
        return {
            "ocr_status": "completed" if self.combined_text.strip() else "failed",
            "ocr_page_count": len(self.pages),
            "ocr_confidence_avg": round(self.average_confidence, 4),
            "ocr_engine": self.engine_name,
        }


class OcrEngine(ABC):
    """Pluggable OCR backend for Kaithi and Hindi document processing."""

    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def ocr_page(self, page_index: int, png_bytes: bytes, *, text_layer: str = "") -> OcrPageResult: ...

    def ocr_document(self, data: bytes) -> OcrDocumentResult:
        from backend.services.pdf.to_image import PdfToImageService
        from backend.services.pdf.normalizer import TextNormalizerService

        renderer = PdfToImageService()
        normalizer = TextNormalizerService()
        page_images, _ = renderer.render_pages(data)

        pages: list[OcrPageResult] = []
        for page_image in page_images:
            import fitz

            doc = fitz.open(stream=data, filetype="pdf")
            try:
                text_layer = doc[page_image.page_index].get_text("text").strip()
            finally:
                doc.close()
            pages.append(self.ocr_page(page_image.page_index, page_image.png_bytes, text_layer=text_layer))

        combined = normalizer.normalize("\n\n".join(p.text for p in pages if p.text))
        confidences = [p.average_confidence for p in pages if p.text]
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
        methods = {p.method for p in pages}
        if "text" in methods and "ocr" in methods:
            method = "hybrid"
        elif "text" in methods:
            method = "text"
        else:
            method = "ocr"

        return OcrDocumentResult(
            pages=pages,
            combined_text=combined,
            method=method,
            average_confidence=avg_conf,
            engine_name=self.name,
        )
