"""Text cleaning & normalization.

Stage 2 of the dataset processing pipeline. Removes noise (HTML, control
characters, corrupted bytes), collapses redundant whitespace, and normalizes
repeated/unnecessary punctuation while preserving the original text.

Example:
    "  कहानी   है!!! "  ->  "कहानी है"
"""

from __future__ import annotations

import re
import unicodedata

_HTML_TAG = re.compile(r"<[^>]+>")
_WHITESPACE = re.compile(r"\s+")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_REPEATED_PUNCT = re.compile(r"([!?.,;:।॥])\1+")

# Emphasis punctuation treated as "unnecessary" noise for this corpus.
_NOISE_PUNCT = re.compile(r"[!?]+")
REPLACEMENT_CHAR = "\uFFFD"


def clean_text(text: str | None, *, drop_noise_punct: bool = True) -> str:
    """Return a cleaned, normalized copy of *text*.

    - strips HTML tags
    - removes corrupted (U+FFFD) and control characters
    - collapses repeated punctuation and whitespace
    - optionally drops emphasis punctuation (! ?) as noise
    - applies Unicode NFC normalization
    """
    if not text:
        return ""

    text = unicodedata.normalize("NFC", text)
    text = _HTML_TAG.sub(" ", text)
    text = text.replace(REPLACEMENT_CHAR, "")
    text = _CONTROL.sub("", text)
    text = _REPEATED_PUNCT.sub(r"\1", text)
    if drop_noise_punct:
        text = _NOISE_PUNCT.sub("", text)
    text = _WHITESPACE.sub(" ", text)
    return text.strip()


def is_empty_after_clean(text: str | None) -> bool:
    return not clean_text(text)
