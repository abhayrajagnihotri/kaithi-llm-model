"""Language pair alignment.

Stage 4 of the dataset processing pipeline. Normalizes the many possible
input field names into a canonical raw record and produces an aligned
training pair {instruction, input, output}.

Supported input fields:
    kaithi_script / input / kaithi / source   -> Kaithi source script
    kaithi_text   / kaithi_transliteration     -> optional Kaithi transcript
    hindi / output / hindi_translation / target -> Hindi target
"""

from __future__ import annotations

from dataclasses import dataclass

INSTRUCTION = "Convert Kaithi script to Hindi"

_KAITHI_SCRIPT_KEYS = ("kaithi_script", "input", "kaithi", "source")
_KAITHI_TEXT_KEYS = ("kaithi_text", "kaithi_transliteration", "transcript")
_HINDI_KEYS = ("hindi", "output", "hindi_translation", "translation", "target")


@dataclass(frozen=True)
class RawRecord:
    kaithi_script: str
    kaithi_text: str
    hindi: str

    def has_source(self) -> bool:
        return bool(self.kaithi_script.strip() or self.kaithi_text.strip())

    def preferred_source(self) -> str:
        return self.kaithi_script.strip() or self.kaithi_text.strip()


def _first(record: dict, keys: tuple[str, ...]) -> str:
    for key in keys:
        value = record.get(key)
        if value:
            return str(value).strip()
    return ""


def normalize_record(record: dict) -> RawRecord:
    """Coerce an arbitrary uploaded record into a canonical RawRecord."""
    return RawRecord(
        kaithi_script=_first(record, _KAITHI_SCRIPT_KEYS),
        kaithi_text=_first(record, _KAITHI_TEXT_KEYS),
        hindi=_first(record, _HINDI_KEYS),
    )


def align_pair(
    record: RawRecord,
    *,
    instruction: str = INSTRUCTION,
    include_kaithi_text: bool = True,
) -> dict | None:
    """Build an aligned training record, or None if a required field is missing.

    The Kaithi *script* is preferred as the model input; if only the Kaithi
    *text* transcript is present it is used instead. Optional fields are only
    attached when available.
    """
    source = record.preferred_source()
    if not source or not record.hindi.strip():
        return None

    aligned: dict[str, str] = {
        "instruction": instruction,
        "input": source,
        "output": record.hindi.strip(),
    }
    if include_kaithi_text and record.kaithi_text.strip() and record.kaithi_script.strip():
        aligned["kaithi_text"] = record.kaithi_text.strip()
    return aligned
