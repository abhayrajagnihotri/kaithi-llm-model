"""Parse combined Kaithi + Hindi uploads (JSON, JSONL, TXT, PDF)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from backend.services.pipeline.alignment import normalize_record
from backend.services.pair_parsers import parse_pdf_content, parse_txt_content
from backend.services.pdf.validation import PdfDatasetValidator

_pdf_validator = PdfDatasetValidator()

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CombinedParseResult:
    records: tuple[dict, ...]
    error: str | None = None
    extraction_method: str | None = None
    pdf_metadata: dict | None = None
    page_images: tuple[tuple[int, bytes], ...] = ()


def parse_combined_upload(data: bytes, filename: str, *, dataset_id: str | None = None) -> CombinedParseResult:
    ext = _extension(filename)
    extraction_method: str | None = None

    if ext == ".pdf":
        try:
            from backend.services.pdf_extraction import extract_pdf_for_dataset

            extracted = extract_pdf_for_dataset(data, dataset_id=dataset_id)
            text = extracted.text
            extraction_method = extracted.method
            pdf_metadata = extracted.to_metadata()
            pdf_metadata["processing_stage"] = extracted.processing_stage

            if extracted.validation_error:
                return CombinedParseResult(
                    (),
                    extracted.validation_error,
                    extraction_method,
                    pdf_metadata,
                )

            records = list(extracted.records)
            if not records and text.strip():
                records = parse_pdf_content(text)

            validation = _pdf_validator.validate(
                records,
                raw_text=text,
                extraction_method=extraction_method,
                ocr_confidence=extracted.ocr_confidence_avg,
                pdf_type=extracted.pdf_type,
                analysis_reason=extracted.analysis_reason,
            )
            if not validation.valid:
                return CombinedParseResult(
                    (),
                    validation.error,
                    extraction_method,
                    {**pdf_metadata, **validation.__dict__},
                )

            pdf_metadata = {
                **pdf_metadata,
                "processing_stage": "TRAINING_READY",
                "extracted_pairs_count": len(records),
                "extracted_text": text,
                "page_image_count": len(extracted.page_images),
            }
            return CombinedParseResult(
                tuple(records),
                None,
                extraction_method,
                pdf_metadata,
                page_images=extracted.page_images,
            )
        except Exception as exc:
            logger.exception("PDF extraction failed for %s", filename)
            return CombinedParseResult((), f"Failed to extract text from PDF: {exc}")

    elif ext == ".jsonl":
        records = _parse_jsonl(data)
    elif ext == ".json":
        records = _parse_json(data)
    elif ext == ".txt":
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            return CombinedParseResult((), "Text file must be valid UTF-8.")
        records = parse_txt_content(text)
    else:
        return CombinedParseResult(
            (),
            "Unsupported combined file format. Allowed: JSON, JSONL, TXT, PDF.",
        )

    error = _validate_combined_records(records)
    if error:
        return CombinedParseResult((), error, extraction_method)
    return CombinedParseResult(tuple(records), None, extraction_method)


def _extension(filename: str) -> str:
    return f".{filename.rsplit('.', 1)[-1].lower()}" if "." in filename else ""


def _parse_jsonl(data: bytes) -> list[dict]:
    text = data.decode("utf-8", errors="replace")
    records: list[dict] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            records.append(dict(parsed))
    return records


def _parse_json(data: bytes) -> list[dict]:
    text = data.decode("utf-8", errors="replace")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return []
    if isinstance(parsed, list):
        return [dict(item) for item in parsed if isinstance(item, dict)]
    if isinstance(parsed, dict):
        return [dict(parsed)]
    return []


def _validate_combined_records(records: list[dict]) -> str | None:
    if not records:
        return "Combined file does not contain valid Kaithi–Hindi pairs."

    has_kaithi = False
    has_hindi = False
    valid_pairs = 0

    for record in records:
        normalized = normalize_record(record)
        if normalized.has_source():
            has_kaithi = True
        if normalized.hindi.strip():
            has_hindi = True
        if normalized.has_source() and normalized.hindi.strip():
            valid_pairs += 1

    if not has_kaithi and not has_hindi:
        return "Combined file does not contain Kaithi and Hindi data."
    if not has_kaithi:
        return "Combined file does not contain Kaithi data."
    if not has_hindi:
        return "Combined file does not contain Hindi data."
    if valid_pairs == 0:
        return "Combined file does not contain valid Kaithi–Hindi pairs."
    return None
