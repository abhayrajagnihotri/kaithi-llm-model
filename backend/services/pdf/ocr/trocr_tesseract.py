"""TrOCR (Kaithi) + Tesseract (Hindi) OCR engine — default production backend."""

from __future__ import annotations

import io
import logging
import tempfile
from pathlib import Path

from backend.services.pdf.ocr.base import OcrEngine, OcrPageResult, OcrRegionResult
from backend.services.pdf.to_image import PdfPageImage, PdfToImageService
from backend.services.script_detection import contains_hindi, contains_kaithi, script_counts

logger = logging.getLogger(__name__)

_predictor = None
_tesseract_checked: bool | None = None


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


def _page_has_usable_text(text: str) -> bool:
    kaithi, hindi = script_counts(text)
    return kaithi >= 2 and hindi >= 2


class TrocrTesseractOcrEngine(OcrEngine):
    """Kaithi via TrOCR, Hindi via Tesseract — matches existing production stack."""

    @property
    def name(self) -> str:
        return "trocr+tesseract"

    def ocr_page(self, page_index: int, png_bytes: bytes, *, text_layer: str = "") -> OcrPageResult:
        if _page_has_usable_text(text_layer):
            return OcrPageResult(
                page_index=page_index,
                text=text_layer,
                method="text",
                kaithi_confidence=1.0,
                hindi_confidence=1.0,
            )

        renderer = PdfToImageService()
        page_image = PdfPageImage(page_index=page_index, png_bytes=png_bytes, width=0, height=0)
        regions = renderer.render_page_regions(page_image)

        kaithi_parts: list[str] = []
        hindi_parts: list[str] = []
        kaithi_scores: list[float] = []
        hindi_scores: list[float] = []
        region_results: list[OcrRegionResult] = []

        for label, region_png in regions:
            if label in {"kaithi", "full"}:
                text, conf = self._ocr_kaithi(region_png)
                if text:
                    kaithi_parts.append(text)
                    kaithi_scores.append(conf)
                    region_results.append(OcrRegionResult("kaithi", text, conf, "trocr"))
            if label in {"hindi", "full"}:
                text, conf = self._ocr_hindi(region_png)
                if text:
                    hindi_parts.append(text)
                    hindi_scores.append(conf)
                    region_results.append(OcrRegionResult("hindi", text, conf, "tesseract"))
            if label == "full" and not hindi_parts:
                text, conf = self._ocr_kaithi(region_png)
                if text and contains_hindi(text) and not contains_kaithi(text):
                    hindi_parts.append(text)
                    hindi_scores.append(conf)
                    region_results.append(OcrRegionResult("hindi", text, conf, "trocr"))

        kaithi_text = "\n".join(kaithi_parts).strip()
        hindi_text = "\n".join(hindi_parts).strip()

        if kaithi_text and hindi_text:
            combined = f"{kaithi_text}\n{hindi_text}"
        elif kaithi_text or hindi_text:
            combined = kaithi_text or hindi_text
        else:
            combined = text_layer

        return OcrPageResult(
            page_index=page_index,
            text=combined.strip(),
            method="ocr",
            regions=region_results,
            kaithi_confidence=max(kaithi_scores) if kaithi_scores else 0.0,
            hindi_confidence=max(hindi_scores) if hindi_scores else 0.0,
        )

    @staticmethod
    def _ocr_kaithi(image_bytes: bytes) -> tuple[str, float]:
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

    @staticmethod
    def _ocr_hindi(image_bytes: bytes) -> tuple[str, float]:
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
