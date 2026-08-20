"""Quality scoring.

Stage 5 of the dataset processing pipeline. Combines the outputs of the
earlier stages into a single 0–100 quality score and an approved/rejected
status.

Scoring factors (penalties applied to a perfect score of 100):
    - missing Hindi target                 -> heavy penalty
    - missing Kaithi source                -> heavy penalty
    - invalid Kaithi unicode               -> penalty
    - invalid Hindi unicode                -> penalty
    - character corruption                 -> penalty
    - duplicate pair                       -> penalty
    - text too short                       -> small penalty
"""

from __future__ import annotations

from dataclasses import dataclass

from backend.services.pipeline.alignment import RawRecord
from backend.services.pipeline.unicode_validation import (
    UnicodeValidationResult,
    validate_devanagari,
    validate_kaithi,
)

DEFAULT_APPROVAL_THRESHOLD = 70
_MIN_REASONABLE_LENGTH = 2

_PENALTIES = {
    "missing_hindi": 60,
    "missing_source": 50,
    "invalid_kaithi": 40,
    "invalid_hindi": 40,
    "corruption": 30,
    "duplicate": 50,
    "too_short": 10,
}

STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"


@dataclass(frozen=True)
class QualityResult:
    quality_score: int
    status: str
    unicode_valid: bool
    errors: tuple[str, ...]
    is_duplicate: bool

    def to_dict(self) -> dict:
        return {
            "quality_score": self.quality_score,
            "status": self.status,
            "unicode_valid": self.unicode_valid,
            "errors": list(self.errors),
            "is_duplicate": self.is_duplicate,
        }


def score_record(
    record: RawRecord,
    *,
    is_duplicate: bool = False,
    kaithi_result: UnicodeValidationResult | None = None,
    hindi_result: UnicodeValidationResult | None = None,
    approval_threshold: int = DEFAULT_APPROVAL_THRESHOLD,
) -> QualityResult:
    """Compute a quality score for a normalized record.

    Unicode validation is run lazily if results are not provided. A score at or
    above *approval_threshold* yields ``approved``; otherwise ``rejected``.
    """
    errors: list[str] = []
    score = 100

    has_source = bool(record.preferred_source())
    has_hindi = bool(record.hindi.strip())

    if not has_hindi:
        score -= _PENALTIES["missing_hindi"]
        errors.append("Hindi translation is missing.")
    if not has_source:
        score -= _PENALTIES["missing_source"]
        errors.append("Kaithi source (script or text) is missing.")

    unicode_valid = True

    # Only validate Kaithi unicode when the source is the Kaithi script itself.
    if record.kaithi_script.strip():
        kaithi_result = kaithi_result or validate_kaithi(record.kaithi_script)
        if not kaithi_result.unicode_valid:
            score -= _PENALTIES["invalid_kaithi"]
            errors.extend(kaithi_result.errors)
            unicode_valid = False
        if kaithi_result.corrupted_chars:
            score -= _PENALTIES["corruption"]

    if has_hindi:
        hindi_result = hindi_result or validate_devanagari(record.hindi)
        if not hindi_result.unicode_valid:
            score -= _PENALTIES["invalid_hindi"]
            errors.extend(hindi_result.errors)
            unicode_valid = False
        if hindi_result.corrupted_chars:
            score -= _PENALTIES["corruption"]

    if is_duplicate:
        score -= _PENALTIES["duplicate"]
        errors.append("Duplicate Kaithi-Hindi pair.")

    if has_hindi and len(record.hindi.strip()) < _MIN_REASONABLE_LENGTH:
        score -= _PENALTIES["too_short"]
        errors.append("Hindi text is too short.")

    score = max(0, min(100, score))
    status = STATUS_APPROVED if (score >= approval_threshold and not is_duplicate) else STATUS_REJECTED

    return QualityResult(
        quality_score=score,
        status=status,
        unicode_valid=unicode_valid,
        errors=tuple(errors),
        is_duplicate=is_duplicate,
    )
