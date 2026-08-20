"""Shared Kaithi-Hindi pair parsing heuristics for TXT and PDF content."""

from __future__ import annotations

import re

from backend.services.script_detection import (
    contains_hindi,
    contains_kaithi,
    dominant_script,
)

_KAITHI_LABEL = re.compile(r"(?i)^(?:kaithi(?:\s+script|\s+text)?)\s*[:=\-]\s*(.+)$")
_HINDI_LABEL = re.compile(r"(?i)^(?:hindi(?:\s+translation|\s+text)?)\s*[:=\-]\s*(.+)$")
_LINE_DELIMITERS = ("\t", " | ", " || ", " --- ", " – ", " — ")


def parse_pdf_content(text: str) -> list[dict]:
    for parser in (
        parse_labeled_blocks,
        parse_delimited_lines,
        parse_vertical_page_pairs,
        parse_line_pairs,
    ):
        records = parser(text)
        if records:
            return records
    return []


def parse_vertical_page_pairs(text: str) -> list[dict]:
    """Parse book-style pages: Kaithi block followed by Hindi block within each page."""
    records: list[dict] = []
    pages = [chunk.strip() for chunk in text.split("\n\n") if chunk.strip()]
    for page in pages:
        lines = [line.strip() for line in page.splitlines() if line.strip()]
        if len(lines) < 2:
            continue

        kaithi_lines: list[str] = []
        hindi_lines: list[str] = []
        phase = "kaithi"
        for line in lines:
            script = dominant_script(line)
            if script == "kaithi":
                if phase == "hindi" and hindi_lines:
                    pair = pair_from_parts(" ".join(kaithi_lines), " ".join(hindi_lines))
                    if pair:
                        records.append(pair)
                    kaithi_lines = [line]
                    hindi_lines = []
                    phase = "kaithi"
                    continue
                phase = "kaithi"
                kaithi_lines.append(line)
            elif script == "hindi":
                phase = "hindi"
                hindi_lines.append(line)
            elif script == "mixed":
                pair = split_mixed_line(line)
                if pair:
                    records.append(pair)

        if kaithi_lines and hindi_lines:
            pair = pair_from_parts(" ".join(kaithi_lines), " ".join(hindi_lines))
            if pair:
                records.append(pair)
    return records


def parse_txt_content(text: str) -> list[dict]:
    labeled = parse_labeled_blocks(text)
    if labeled:
        return labeled
    delimiter_pairs = parse_delimited_lines(text)
    if delimiter_pairs:
        return delimiter_pairs
    return parse_line_pairs(text)


def parse_labeled_blocks(text: str) -> list[dict]:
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


def parse_delimited_lines(text: str) -> list[dict]:
    records: list[dict] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        for delimiter in _LINE_DELIMITERS:
            if delimiter not in line:
                continue
            left, right = line.split(delimiter, 1)
            pair = pair_from_parts(left.strip(), right.strip())
            if pair:
                records.append(pair)
            break
    return records


def parse_line_pairs(text: str) -> list[dict]:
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
            pair = split_mixed_line(line)
            if pair:
                records.append(pair)
                index += 1
                continue
        index += 1
    return records


def split_mixed_line(line: str) -> dict | None:
    for delimiter in _LINE_DELIMITERS:
        if delimiter in line:
            left, right = line.split(delimiter, 1)
            return pair_from_parts(left.strip(), right.strip())
    return None


def pair_from_parts(kaithi_part: str, hindi_part: str) -> dict | None:
    if not kaithi_part or not hindi_part:
        return None
    kaithi_script = dominant_script(kaithi_part)
    hindi_script = dominant_script(hindi_part)
    if kaithi_script in {"kaithi", "mixed"} and hindi_script in {"hindi", "mixed"}:
        return {"kaithi_script": kaithi_part, "hindi": hindi_part}
    if contains_kaithi(kaithi_part) and contains_hindi(hindi_part):
        return {"kaithi_script": kaithi_part, "hindi": hindi_part}
    return None
