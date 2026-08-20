"""Per-record processing pipeline orchestrator.

Chains the individual stages:

    Raw record
        -> Unicode validation
        -> Text cleaning
        -> Duplicate detection
        -> Language pair alignment
        -> Quality scoring
        -> Aligned training pair (if approved)
"""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.services.pipeline.alignment import RawRecord, align_pair, normalize_record
from backend.services.pipeline.duplicate_detection import DuplicateTracker
from backend.services.pipeline.quality_scoring import (
    DEFAULT_APPROVAL_THRESHOLD,
    STATUS_APPROVED,
    score_record,
)
from backend.services.pipeline.text_cleaning import clean_text
from backend.services.pipeline.unicode_validation import validate_devanagari, validate_kaithi


@dataclass
class RecordResult:
    original: dict
    cleaned: dict
    aligned: dict | None
    unicode_valid: bool
    quality_score: int
    status: str
    is_duplicate: bool
    errors: list[str] = field(default_factory=list)


@dataclass
class PipelineReport:
    total_records: int = 0
    valid_records: int = 0
    rejected_records: int = 0
    duplicate_records: int = 0
    average_quality_score: float = 0.0
    approved_pairs: list[dict] = field(default_factory=list)
    results: list[RecordResult] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "total_records": self.total_records,
            "valid_records": self.valid_records,
            "rejected_records": self.rejected_records,
            "duplicate_records": self.duplicate_records,
            "average_quality_score": round(self.average_quality_score, 2),
        }


def process_record(
    record: dict,
    *,
    tracker: DuplicateTracker | None = None,
    approval_threshold: int = DEFAULT_APPROVAL_THRESHOLD,
) -> RecordResult:
    """Run a single raw record through every pipeline stage."""
    tracker = tracker if tracker is not None else DuplicateTracker()

    normalized = normalize_record(record)

    cleaned = RawRecord(
        kaithi_script=clean_text(normalized.kaithi_script, drop_noise_punct=False),
        kaithi_text=clean_text(normalized.kaithi_text),
        hindi=clean_text(normalized.hindi),
    )

    kaithi_result = validate_kaithi(cleaned.kaithi_script) if cleaned.kaithi_script else None
    hindi_result = validate_devanagari(cleaned.hindi) if cleaned.hindi else None

    is_duplicate = tracker.check_and_add(cleaned.preferred_source(), cleaned.hindi)

    quality = score_record(
        cleaned,
        is_duplicate=is_duplicate,
        kaithi_result=kaithi_result,
        hindi_result=hindi_result,
        approval_threshold=approval_threshold,
    )

    aligned = align_pair(cleaned) if quality.status == STATUS_APPROVED else None

    return RecordResult(
        original=record,
        cleaned={
            "kaithi_script": cleaned.kaithi_script,
            "kaithi_text": cleaned.kaithi_text,
            "hindi": cleaned.hindi,
        },
        aligned=aligned,
        unicode_valid=quality.unicode_valid,
        quality_score=quality.quality_score,
        status=quality.status,
        is_duplicate=is_duplicate,
        errors=list(quality.errors),
    )


def run_pipeline(
    records: list[dict],
    *,
    existing_signatures: set[str] | None = None,
    approval_threshold: int = DEFAULT_APPROVAL_THRESHOLD,
) -> PipelineReport:
    """Process a batch of raw records and aggregate statistics."""
    tracker = DuplicateTracker(existing_signatures)
    report = PipelineReport()

    score_total = 0
    for record in records:
        result = process_record(record, tracker=tracker, approval_threshold=approval_threshold)
        report.results.append(result)
        report.total_records += 1
        score_total += result.quality_score

        if result.is_duplicate:
            report.duplicate_records += 1
        if result.status == STATUS_APPROVED and result.aligned:
            report.valid_records += 1
            report.approved_pairs.append(result.aligned)
        else:
            report.rejected_records += 1

    if report.total_records:
        report.average_quality_score = score_total / report.total_records

    return report
