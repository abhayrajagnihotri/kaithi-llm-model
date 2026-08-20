"""Unicode validation for Kaithi script and Devanagari (Hindi).

Stage 1 of the dataset processing pipeline. Detects corrupted characters,
verifies that text actually belongs to the expected script, and reports
machine-readable validation errors.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field

# Unicode block boundaries (inclusive).
KAITHI_RANGE = (0x11080, 0x110CF)
DEVANAGARI_RANGES = (
    (0x0900, 0x097F),  # Devanagari
    (0xA8E0, 0xA8FF),  # Devanagari Extended
    (0x1CD0, 0x1CFF),  # Vedic Extensions
)

REPLACEMENT_CHAR = "\uFFFD"
ZERO_WIDTH = {"\u200c", "\u200d"}  # ZWNJ / ZWJ — valid in Indic text
_DANDA = {"\u0964", "\u0965"}  # । ॥

# Characters that are always acceptable regardless of script.
_NEUTRAL_PUNCT = set(" \t\n\r.,;:!?'\"()[]{}-—–…/\u0964\u0965")
_DIGITS = set("0123456789")


@dataclass(frozen=True)
class UnicodeValidationResult:
    unicode_valid: bool
    errors: tuple[str, ...] = field(default_factory=tuple)
    script_chars: int = 0
    corrupted_chars: int = 0

    def to_dict(self) -> dict:
        return {
            "unicode_valid": self.unicode_valid,
            "errors": list(self.errors),
        }


def _in_ranges(code_point: int, ranges: tuple[tuple[int, int], ...]) -> bool:
    return any(low <= code_point <= high for low, high in ranges)


def _is_neutral(char: str) -> bool:
    if char in _NEUTRAL_PUNCT or char in _DIGITS or char in ZERO_WIDTH:
        return True
    category = unicodedata.category(char)
    # Punctuation, separators and symbols are script-neutral.
    return category[0] in {"P", "Z", "S"}


def _is_corrupted(char: str) -> bool:
    if char == REPLACEMENT_CHAR:
        return True
    category = unicodedata.category(char)
    # Control / surrogate / unassigned characters (except common whitespace).
    if category in {"Cc", "Cs", "Cn"} and char not in {"\t", "\n", "\r"}:
        return True
    return False


def _validate(text: str, *, script_name: str, ranges: tuple[tuple[int, int], ...]) -> UnicodeValidationResult:
    if text is None:
        text = ""
    text = text.strip()
    if not text:
        return UnicodeValidationResult(unicode_valid=False, errors=(f"{script_name} text is empty.",))

    errors: list[str] = []
    script_chars = 0
    corrupted = 0
    foreign_script = 0

    for char in text:
        if _is_corrupted(char):
            corrupted += 1
            continue
        code_point = ord(char)
        if _in_ranges(code_point, ranges):
            script_chars += 1
        elif _is_neutral(char):
            continue
        else:
            foreign_script += 1

    if corrupted:
        errors.append(f"{script_name} contains {corrupted} corrupted/invalid character(s).")
    if script_chars == 0:
        errors.append(f"No valid {script_name} characters detected.")
    if foreign_script > script_chars and script_chars >= 0 and foreign_script > 0:
        errors.append(f"{script_name} text contains characters outside the {script_name} script.")

    return UnicodeValidationResult(
        unicode_valid=len(errors) == 0,
        errors=tuple(errors),
        script_chars=script_chars,
        corrupted_chars=corrupted,
    )


def validate_kaithi(text: str | None) -> UnicodeValidationResult:
    """Validate that *text* is well-formed Kaithi (U+11080–U+110CF)."""
    return _validate(text or "", script_name="Kaithi", ranges=(KAITHI_RANGE,))


def validate_devanagari(text: str | None) -> UnicodeValidationResult:
    """Validate that *text* is well-formed Devanagari/Hindi."""
    return _validate(text or "", script_name="Hindi", ranges=DEVANAGARI_RANGES)


def contains_replacement_char(text: str | None) -> bool:
    return bool(text) and REPLACEMENT_CHAR in text
