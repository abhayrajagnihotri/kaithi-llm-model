"""Parse combined Kaithi + Hindi uploads (JSON, JSONL, TXT, PDF)."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass

from backend.services.pipeline.alignment import normalize_record
from backend.services.script_detection import (
    contains_hindi,
    contains_kaithi,
    dominant_script,
)

logger = logging.getLogger(__name__)

_KAITHI_LABEL = re.compile(r"(?i)^(?:kaithi(?:\s+script|\s+text)?)\s*[:=\-]\s*(.+)$")
_HINDI_LABEL = re.compile(r"(?i)^(?:hindi(?:\s+translation|\s+text)?)\s*[:=\-]\s*(.+)$")
_LINE_DELIMITERS = ("\t", " | ", " || ", " --- ", " – ", " — ")


@dataclass(frozen=True)
class CombinedParseResult:
    records: tuple[dict, ...]
    error: str | None = None
    extraction_method: str | None = None


def parse_combined_upload(data: bytes, filename: str) -> CombinedParseResult:
    ext = _extension(filename)
    extraction_method: str | None = None

    if ext == ".pdf":
        try:
            from backend.services.pdf_extraction import extract_pdf_content

            text, extraction_method = extract_pdf_content(data)
        except Exception as exc:
            logger.exception("PDF extraction failed for %s", filename)
            return CombinedParseResult((), f"Failed to extract text from PDF: {exc}")
        if not text.strip():
            return CombinedParseResult(
                (),
                "PDF does not contain extractable Kaithi and Hindi data.",
                extraction_method,
            )
        records = _parse_txt_content(text)
    elif ext == ".jsonl":
        records = _parse_jsonl(data)
    elif ext == ".json":
        records = _parse_json(data)
    elif ext == ".txt":
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            return CombinedParseResult((), "Text file must be valid UTF-8.")
        records = _parse_txt_content(text)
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


def _parse_txt_content(text: str) -> list[dict]:
    labeled = _parse_labeled_blocks(text)
    if labeled:
        return labeled

    delimiter_pairs = _parse_delimited_lines(text)
    if delimiter_pairs:
        return delimiter_pairs

    return _parse_line_pairs(text)


def _parse_labeled_blocks(text: str) -> list[dict]:
    records: list[dict] = []
    current_kaithi: list[str] = []
    current_hindi: list[str] = []
    mode: str | None = None

    def flush() -> None:
        nonlocal current_kaithi, current_hindi, mode
        kaithi = " ".join(current_kaithi).strip()
        hindi = " ".join(current_hindi).strip()
        if kaithi and hindi:
            records.append({"kaithi_script": kaithi, "hindi": hindi})
        current_kaithi = []
        current_hindi = []
        mode = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            if mode:
                flush()
            continue

        kaithi_match = _KAITHI_LABEL.match(line)
        hindi_match = _HINDI_LABEL.match(line)
        if kaithi_match:
            if mode == "hindi" and current_hindi:
                flush()
            mode = "kaithi"
            current_kaithi.append(kaithi_match.group(1).strip())
            continue
        if hindi_match:
            mode = "hindi"
            current_hindi.append(hindi_match.group(1).strip())
            continue
        if mode == "kaithi":
            current_kaithi.append(line)
        elif mode == "hindi":
            current_hindi.append(line)

    if mode:
        flush()
    return records


def _parse_delimited_lines(text: str) -> list[dict]:
    records: list[dict] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        for delimiter in _LINE_DELIMITERS:
            if delimiter not in line:
                continue
            left, right = line.split(delimiter, 1)
            pair = _pair_from_parts(left.strip(), right.strip())
            if pair:
                records.append(pair)
            break
    return records


def _parse_line_pairs(text: str) -> list[dict]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    records: list[dict] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        script = dominant_script(line)
        if script == "kaithi":
            hindi_line = lines[index + 1] if index + 1 < len(lines) else ""
            if hindi_line and dominant_script(hindi_line) in {"hindi", "mixed"}:
                records.append({"kaithi_script": line, "hindi": hindi_line})
                index += 2
                continue
        elif script == "mixed":
            pair = _split_mixed_line(line)
            if pair:
                records.append(pair)
                index += 1
                continue
        index += 1
    return records


def _split_mixed_line(line: str) -> dict | None:
    for delimiter in _LINE_DELIMITERS:
        if delimiter in line:
            left, right = line.split(delimiter, 1)
            return _pair_from_parts(left.strip(), right.strip())
    return None


def _pair_from_parts(kaithi_part: str, hindi_part: str) -> dict | None:
    if not kaithi_part or not hindi_part:
        return None
    kaithi_script = dominant_script(kaithi_part)
    hindi_script = dominant_script(hindi_part)
    if kaithi_script in {"kaithi", "mixed"} and hindi_script in {"hindi", "mixed"}:
        return {"kaithi_script": kaithi_part, "hindi": hindi_part}
    if contains_kaithi(kaithi_part) and contains_hindi(hindi_part):
        return {"kaithi_script": kaithi_part, "hindi": hindi_part}
    return None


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
