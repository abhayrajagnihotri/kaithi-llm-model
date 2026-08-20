"""Detect Kaithi and Devanagari (Hindi) script in plain text."""

from __future__ import annotations

KAITHI_RANGE = (0x11080, 0x110CF)
DEVANAGARI_RANGES = (
    (0x0900, 0x097F),
    (0xA8E0, 0xA8FF),
    (0x1CD0, 0x1CFF),
)

_NEUTRAL = set(" \t\n\r.,;:!?'\"()[]{}-—–…/\u0964\u0965")
_DIGITS = set("0123456789")


def _in_ranges(code_point: int, ranges: tuple[tuple[int, int], ...]) -> bool:
    return any(low <= code_point <= high for low, high in ranges)


def _is_neutral(char: str) -> bool:
    if char in _NEUTRAL or char in _DIGITS:
        return True
    import unicodedata

    return unicodedata.category(char)[0] in {"P", "Z", "S"}


def script_counts(text: str) -> tuple[int, int]:
    """Return ``(kaithi_char_count, hindi_char_count)``."""
    kaithi = hindi = 0
    for char in text:
        if _is_neutral(char):
            continue
        code_point = ord(char)
        if KAITHI_RANGE[0] <= code_point <= KAITHI_RANGE[1]:
            kaithi += 1
        elif _in_ranges(code_point, DEVANAGARI_RANGES):
            hindi += 1
    return kaithi, hindi


def dominant_script(text: str) -> str | None:
    kaithi, hindi = script_counts(text)
    if kaithi == 0 and hindi == 0:
        return None
    if kaithi > hindi:
        return "kaithi"
    if hindi > kaithi:
        return "hindi"
    return "mixed"


def contains_kaithi(text: str) -> bool:
    return script_counts(text)[0] > 0


def contains_hindi(text: str) -> bool:
    return script_counts(text)[1] > 0
