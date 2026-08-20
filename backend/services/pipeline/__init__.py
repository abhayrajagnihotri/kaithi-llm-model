"""Dataset processing pipeline.

Converts uploaded raw Kaithi/Hindi data into clean, training-ready datasets:

    Raw record
        -> Unicode validation        (unicode_validation)
        -> Text cleaning             (text_cleaning)
        -> Duplicate detection       (duplicate_detection)
        -> Language pair alignment   (alignment)
        -> Quality scoring           (quality_scoring)
        -> Training dataset generation (dataset_generator)

The orchestrator lives in ``record_pipeline``.
"""

from __future__ import annotations

from backend.services.pipeline.alignment import (
    INSTRUCTION,
    RawRecord,
    align_pair,
    normalize_record,
)
from backend.services.pipeline.dataset_generator import (
    GeneratedDataset,
    generate_dataset,
    split_records,
)
from backend.services.pipeline.duplicate_detection import (
    DuplicateTracker,
    pair_signature,
)
from backend.services.pipeline.quality_scoring import (
    DEFAULT_APPROVAL_THRESHOLD,
    STATUS_APPROVED,
    STATUS_REJECTED,
    QualityResult,
    score_record,
)
from backend.services.pipeline.record_pipeline import (
    PipelineReport,
    RecordResult,
    process_record,
    run_pipeline,
)
from backend.services.pipeline.text_cleaning import clean_text
from backend.services.pipeline.unicode_validation import (
    UnicodeValidationResult,
    validate_devanagari,
    validate_kaithi,
)

__all__ = [
    "INSTRUCTION",
    "RawRecord",
    "align_pair",
    "normalize_record",
    "clean_text",
    "DuplicateTracker",
    "pair_signature",
    "validate_kaithi",
    "validate_devanagari",
    "UnicodeValidationResult",
    "score_record",
    "QualityResult",
    "DEFAULT_APPROVAL_THRESHOLD",
    "STATUS_APPROVED",
    "STATUS_REJECTED",
    "process_record",
    "run_pipeline",
    "PipelineReport",
    "RecordResult",
    "generate_dataset",
    "split_records",
    "GeneratedDataset",
]
