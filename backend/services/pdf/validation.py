"""PDF dataset validation — confidence-aware pair checks with detailed errors."""

from __future__ import annotations

from dataclasses import dataclass

from backend.services.pipeline.alignment import normalize_record
from backend.services.script_detection import contains_hindi, contains_kaithi, script_counts

_MIN_KAITHI_CHARS = 2
_MIN_HINDI_CHARS = 2
_MIN_PAIR_CONFIDENCE = 0.25


@dataclass(frozen=True)
class PdfValidationResult:
    valid: bool
    error: str | None = None
    valid_pairs: int = 0
    kaithi_chars: int = 0
    hindi_chars: int = 0
    average_confidence: float | None = None
    duplicate_count: int = 0


class PdfDatasetValidator:
    """Validate extracted Kaithi-Hindi pairs with detailed, actionable errors."""

    def validate(
        self,
        records: list[dict],
        *,
        raw_text: str = "",
        extraction_method: str | None = None,
        ocr_confidence: float | None = None,
        pdf_type: str | None = None,
        analysis_reason: str | None = None,
    ) -> PdfValidationResult:
        text = raw_text.strip()
        kaithi_chars, hindi_chars = script_counts(text)

        if not records and not text:
            if extraction_method in {"ocr", "hybrid"}:
                return PdfValidationResult(
                    valid=False,
                    error="PDF text extraction failed. Scanned document detected. OCR required.",
                )
            return PdfValidationResult(
                valid=False,
                error="PDF text extraction failed. Scanned document detected. OCR required.",
            )

        if not records:
            if extraction_method in {"ocr", "hybrid"}:
                if not text.strip():
                    return PdfValidationResult(
                        valid=False,
                        error="PDF text extraction failed. Scanned document detected. OCR required.",
                    )
                return PdfValidationResult(
                    valid=False,
                    error="OCR completed but no Kaithi-Hindi pairs detected.",
                    kaithi_chars=kaithi_chars,
                    hindi_chars=hindi_chars,
                    average_confidence=ocr_confidence,
                )
            if pdf_type == "scanned" or analysis_reason == "no_text_layer":
                return PdfValidationResult(
                    valid=False,
                    error="PDF text extraction failed. Scanned document detected. OCR required.",
                )
            if kaithi_chars < _MIN_KAITHI_CHARS and hindi_chars < _MIN_HINDI_CHARS:
                return PdfValidationResult(
                    valid=False,
                    error="PDF text extraction failed. Scanned document detected. OCR required.",
                )
            return PdfValidationResult(
                valid=False,
                error="OCR completed but no Kaithi-Hindi pairs detected.",
                kaithi_chars=kaithi_chars,
                hindi_chars=hindi_chars,
            )

        has_kaithi = False
        has_hindi = False
        valid_pairs = 0
        seen: set[tuple[str, str]] = set()
        duplicate_count = 0
        confidences: list[float] = []

        for record in records:
            normalized = normalize_record(record)
            kaithi = normalized.preferred_source()
            hindi = normalized.hindi.strip()
            if normalized.has_source():
                has_kaithi = True
            if hindi:
                has_hindi = True
            if kaithi and hindi:
                signature = (kaithi, hindi)
                if signature in seen:
                    duplicate_count += 1
                    continue
                seen.add(signature)
                valid_pairs += 1
                pair_kaithi, pair_hindi = script_counts(f"{kaithi} {hindi}")
                if pair_kaithi >= _MIN_KAITHI_CHARS and pair_hindi >= _MIN_HINDI_CHARS:
                    confidences.append(min(1.0, (pair_kaithi + pair_hindi) / 20.0))

        avg_conf = ocr_confidence
        if confidences:
            local_avg = sum(confidences) / len(confidences)
            avg_conf = local_avg if avg_conf is None else (avg_conf + local_avg) / 2

        if not has_kaithi and not has_hindi:
            return PdfValidationResult(
                valid=False,
                error="Combined file does not contain Kaithi and Hindi data.",
                average_confidence=avg_conf,
            )
        if not has_kaithi:
            return PdfValidationResult(
                valid=False,
                error="Combined file does not contain Kaithi data.",
                hindi_chars=hindi_chars,
                average_confidence=avg_conf,
            )
        if not has_hindi:
            return PdfValidationResult(
                valid=False,
                error="Combined file does not contain Hindi data.",
                kaithi_chars=kaithi_chars,
                average_confidence=avg_conf,
            )
        if valid_pairs == 0:
            return PdfValidationResult(
                valid=False,
                error="OCR completed but no Kaithi-Hindi pairs detected.",
                kaithi_chars=kaithi_chars,
                hindi_chars=hindi_chars,
                average_confidence=avg_conf,
            )

        if avg_conf is not None and avg_conf < _MIN_PAIR_CONFIDENCE and extraction_method == "ocr":
            return PdfValidationResult(
                valid=False,
                error=(
                    f"OCR confidence too low ({avg_conf:.0%}). "
                    "Upload a higher-quality scan or a structured JSON/JSONL file."
                ),
                valid_pairs=valid_pairs,
                kaithi_chars=kaithi_chars,
                hindi_chars=hindi_chars,
                average_confidence=avg_conf,
            )

        if kaithi_chars < _MIN_KAITHI_CHARS or hindi_chars < _MIN_HINDI_CHARS:
            if not contains_kaithi(text) or not contains_hindi(text):
                return PdfValidationResult(
                    valid=False,
                    error="OCR completed but no Kaithi-Hindi pairs detected.",
                    valid_pairs=valid_pairs,
                    kaithi_chars=kaithi_chars,
                    hindi_chars=hindi_chars,
                    average_confidence=avg_conf,
                )

        return PdfValidationResult(
            valid=True,
            valid_pairs=valid_pairs,
            kaithi_chars=kaithi_chars,
            hindi_chars=hindi_chars,
            average_confidence=avg_conf,
            duplicate_count=duplicate_count,
        )
