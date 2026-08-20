"""Duplicate detection.

Stage 3 of the dataset processing pipeline. Detects exact-duplicate
Kaithi/Hindi pairs both within a single upload and against previously
processed pairs.
"""

from __future__ import annotations

import hashlib

_FIELD_SEPARATOR = "\u241f"  # SYMBOL FOR UNIT SEPARATOR — unlikely in real text


def pair_signature(kaithi: str | None, hindi: str | None) -> str:
    """Stable hash of a (kaithi, hindi) training pair after whitespace trim."""
    normalized = f"{(kaithi or '').strip()}{_FIELD_SEPARATOR}{(hindi or '').strip()}"
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def text_signature(text: str | None) -> str:
    """Stable hash for a single normalized sentence."""
    return hashlib.sha256((text or "").strip().encode("utf-8")).hexdigest()


class DuplicateTracker:
    """Tracks seen pair signatures across a processing batch.

    Seed with `existing` signatures (e.g. from previously processed datasets)
    to detect repeated uploads.
    """

    def __init__(self, existing: set[str] | None = None) -> None:
        self._seen: set[str] = set(existing or set())

    def is_duplicate(self, kaithi: str | None, hindi: str | None) -> bool:
        return pair_signature(kaithi, hindi) in self._seen

    def add(self, kaithi: str | None, hindi: str | None) -> str:
        signature = pair_signature(kaithi, hindi)
        self._seen.add(signature)
        return signature

    def check_and_add(self, kaithi: str | None, hindi: str | None) -> bool:
        """Return True if duplicate; otherwise record the pair and return False."""
        signature = pair_signature(kaithi, hindi)
        if signature in self._seen:
            return True
        self._seen.add(signature)
        return False

    @property
    def signatures(self) -> set[str]:
        return set(self._seen)
