"""Per-page OCR for scanned PDF uploads — Kaithi (TrOCR) and Hindi (Tesseract)."""

from __future__ import annotations

import io
import logging
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from backend.services.script_detection import contains_hindi, contains_kaithi, script_counts
from backend.services.pdf_text_normalizer import normalize_pdf_text

if TYPE_CHECKING:
    import fitz

logger = logging.getLogger(__name__)

_OCR_DPI = 300
_predictor = None
_tesseract_checked: bool | None = None


@dataclass(frozen=True)
class PageOcrResult:
    page_index: int
    text: str
    method: str
    kaithi_confidence: float
    hindi_confidence: float

    @property
    def average_confidence(self) -> float:
        scores = [s for s in (self.kaithi_confidence, self.hindi_confidence) if s > 0]
        return sum(scores) / len(scores) if scores else 0.0


@dataclass
class PdfOcrResult:
    pages: list[PageOcrResult] = field(default_factory=list)
    combined_text: str = ""
    method: str = "ocr"
    average_confidence: float = 0.0

    def to_metadata(self) -> dict:
        return {
            "ocr_status": "completed",
            "ocr_page_count": len(self.pages),
            "ocr_confidence_avg": round(self.average_confidence, 4),
            "ocr_engine_kaithi": "trocr",
            "ocr_engine_hindi": "tesseract" if tesseract_available() else "unavailable",
        }


def tesseract_available() -> bool:
    global _tesseract_checked
    if _tesseract_checked is not None:
        return _tesseract_checked
    try:
        import pytesseract

        pytesseract.get_tesseract_version()
        _tesseract_checked = True
    except Exception:
        _tesseract_checked = False
    return _tesseract_checked


def _get_ocr_predictor():
    global _predictor
    if _predictor is None:
        from src.ocr.inference.predict import OCRPredictor

        _predictor = OCRPredictor()
        _predictor.load_components()
    return _predictor


def _page_text_layer(page: fitz.Page) -> str:
    return page.get_text("text").strip()


def _page_has_usable_text(text: str) -> bool:
    kaithi, hindi = script_counts(text)
    return kaithi >= 2 and hindi >= 2


def _ocr_kaithi_image(image_bytes: bytes) -> tuple[str, float]:
    predictor = _get_ocr_predictor()
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        tmp_path.write_bytes(image_bytes)
        text = predictor.predict(tmp_path).strip()
    finally:
        tmp_path.unlink(missing_ok=True)

    if not text:
        return "", 0.0
    confidence = 0.85 if contains_kaithi(text) else 0.35
    return text, confidence


def _ocr_hindi_image(image_bytes: bytes) -> tuple[str, float]:
    if not tesseract_available():
        return "", 0.0
    try:
        import pytesseract
        from PIL import Image

        image = Image.open(io.BytesIO(image_bytes))
        data = pytesseract.image_to_data(
            image,
            lang="hin+deva",
            config="--psm 6",
            output_type=pytesseract.Output.DICT,
        )
        words: list[str] = []
        confidences: list[float] = []
        for word, conf in zip(data.get("text", []), data.get("conf", [])):
            cleaned = (word or "").strip()
            if not cleaned:
                continue
            try:
                conf_f = float(conf)
            except (TypeError, ValueError):
                conf_f = -1.0
            if conf_f < 0:
                continue
            words.append(cleaned)
            confidences.append(conf_f / 100.0)
        text = " ".join(words).strip()
        if not text:
            return "", 0.0
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.5
        if contains_hindi(text):
            return text, avg_conf
        return text, avg_conf * 0.5
    except Exception as exc:
        logger.warning("Hindi Tesseract OCR failed: %s", exc)
        return "", 0.0


def _render_page_png(page: fitz.Page, *, dpi: int = _OCR_DPI) -> bytes:
    pix = page.get_pixmap(dpi=dpi)
    return pix.tobytes("png")


def _split_regions(page: fitz.Page) -> list[tuple[str, bytes]]:
    """Return labeled PNG regions for column or vertical book layouts."""
    png = _render_page_png(page)
    from PIL import Image

    image = Image.open(io.BytesIO(png))
    width, height = image.size
    regions: list[tuple[str, bytes]] = []

    if width > height * 1.15:
        left = image.crop((0, 0, width // 2, height))
        right = image.crop((width // 2, 0, width, height))
        buf = io.BytesIO()
        left.save(buf, format="PNG")
        regions.append(("kaithi", buf.getvalue()))
        buf = io.BytesIO()
        right.save(buf, format="PNG")
        regions.append(("hindi", buf.getvalue()))
    elif height > width * 1.15:
        top = image.crop((0, 0, width, height // 2))
        bottom = image.crop((0, height // 2, width, height))
        buf = io.BytesIO()
        top.save(buf, format="PNG")
        regions.append(("kaithi", buf.getvalue()))
        buf = io.BytesIO()
        bottom.save(buf, format="PNG")
        regions.append(("hindi", buf.getvalue()))
    else:
        regions.append(("full", png))
    return regions


def _ocr_page(page: fitz.Page, page_index: int) -> PageOcrResult:
    layer = _page_text_layer(page)
    if _page_has_usable_text(layer):
        return PageOcrResult(
            page_index=page_index,
            text=layer,
            method="text",
            kaithi_confidence=1.0,
            hindi_confidence=1.0,
        )

    kaithi_parts: list[str] = []
    hindi_parts: list[str] = []
    kaithi_scores: list[float] = []
    hindi_scores: list[float] = []

    for label, png in _split_regions(page):
        if label in {"kaithi", "full"}:
            text, conf = _ocr_kaithi_image(png)
            if text:
                kaithi_parts.append(text)
                kaithi_scores.append(conf)
        if label in {"hindi", "full"}:
            text, conf = _ocr_hindi_image(png)
            if text:
                hindi_parts.append(text)
                hindi_scores.append(conf)
        if label == "full" and not hindi_parts:
            text, conf = _ocr_kaithi_image(png)
            if text and contains_hindi(text) and not contains_kaithi(text):
                hindi_parts.append(text)
                hindi_scores.append(conf)

    kaithi_text = "\n".join(kaithi_parts).strip()
    hindi_text = "\n".join(hindi_parts).strip()

    if kaithi_text and hindi_text:
        combined = f"{kaithi_text}\n{hindi_text}"
    elif kaithi_text or hindi_text:
        combined = kaithi_text or hindi_text
    else:
        combined = layer

    return PageOcrResult(
        page_index=page_index,
        text=combined.strip(),
        method="ocr",
        kaithi_confidence=max(kaithi_scores) if kaithi_scores else 0.0,
        hindi_confidence=max(hindi_scores) if hindi_scores else 0.0,
    )


def ocr_pdf_bytes(data: bytes) -> PdfOcrResult:
    import fitz

    doc = fitz.open(stream=data, filetype="pdf")
    pages: list[PageOcrResult] = []
    try:
        for index, page in enumerate(doc):
            pages.append(_ocr_page(page, index))
    finally:
        doc.close()

    combined = normalize_pdf_text("\n\n".join(p.text for p in pages if p.text))
    confidences = [p.average_confidence for p in pages if p.text]
    avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
    used_text = any(p.method == "text" for p in pages)
    used_ocr = any(p.method == "ocr" for p in pages)
    if used_text and used_ocr:
        method = "hybrid"
    elif used_text:
        method = "text"
    else:
        method = "ocr"

    return PdfOcrResult(
        pages=pages,
        combined_text=combined,
        method=method,
        average_confidence=avg_conf,
    )
