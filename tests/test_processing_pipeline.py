"""Tests for the dataset processing pipeline stages and orchestrator."""

from __future__ import annotations

import json

from backend.services.pipeline import (
    DuplicateTracker,
    clean_text,
    generate_dataset,
    normalize_record,
    process_record,
    run_pipeline,
    score_record,
    split_records,
    validate_devanagari,
    validate_kaithi,
)
from backend.services.pipeline.alignment import align_pair

KAITHI_SAMPLE = "𑂍𑂯𑂲𑂟𑂱"
HINDI_SAMPLE = "कहानी"


# --------------------------------------------------------------- unicode stage


def test_valid_kaithi_unicode():
    result = validate_kaithi(KAITHI_SAMPLE)
    assert result.unicode_valid is True
    assert result.errors == ()


def test_invalid_kaithi_rejects_latin():
    result = validate_kaithi("hello world")
    assert result.unicode_valid is False
    assert any("Kaithi" in e for e in result.errors)


def test_corrupted_characters_detected():
    result = validate_devanagari("कहानी\ufffd")
    assert result.unicode_valid is False
    assert result.corrupted_chars >= 1


def test_valid_devanagari():
    assert validate_devanagari(HINDI_SAMPLE).unicode_valid is True


def test_empty_text_is_invalid():
    assert validate_kaithi("").unicode_valid is False


# ---------------------------------------------------------------- cleaning stage


def test_clean_text_normalizes_whitespace_and_punct():
    assert clean_text("  कहानी   है!!! ") == "कहानी है"


def test_clean_text_strips_html():
    assert clean_text("<b>कहानी</b>") == "कहानी"


def test_clean_text_removes_corruption():
    assert "\ufffd" not in clean_text("कहानी\ufffd")


# ------------------------------------------------------------- duplicate stage


def test_duplicate_tracker_detects_repeat():
    tracker = DuplicateTracker()
    assert tracker.check_and_add(KAITHI_SAMPLE, HINDI_SAMPLE) is False
    assert tracker.check_and_add(KAITHI_SAMPLE, HINDI_SAMPLE) is True


def test_duplicate_tracker_seeded_with_existing():
    seed = DuplicateTracker()
    seed.add(KAITHI_SAMPLE, HINDI_SAMPLE)
    tracker = DuplicateTracker(seed.signatures)
    assert tracker.is_duplicate(KAITHI_SAMPLE, HINDI_SAMPLE) is True


# ------------------------------------------------------------- alignment stage


def test_alignment_with_script_and_hindi():
    record = normalize_record({"kaithi_script": KAITHI_SAMPLE, "kaithi_text": "", "hindi": HINDI_SAMPLE})
    aligned = align_pair(record)
    assert aligned == {
        "instruction": "Convert Kaithi script to Hindi",
        "input": KAITHI_SAMPLE,
        "output": HINDI_SAMPLE,
    }


def test_alignment_falls_back_to_kaithi_text():
    record = normalize_record({"kaithi_text": "kahani", "hindi": HINDI_SAMPLE})
    aligned = align_pair(record)
    assert aligned is not None
    assert aligned["input"] == "kahani"


def test_alignment_missing_hindi_returns_none():
    record = normalize_record({"kaithi_script": KAITHI_SAMPLE})
    assert align_pair(record) is None


# --------------------------------------------------------------- scoring stage


def test_quality_score_high_for_valid_pair():
    record = normalize_record({"kaithi_script": KAITHI_SAMPLE, "hindi": HINDI_SAMPLE})
    result = score_record(record)
    assert result.quality_score >= 90
    assert result.status == "approved"


def test_quality_score_low_for_missing_hindi():
    record = normalize_record({"kaithi_script": KAITHI_SAMPLE, "hindi": ""})
    result = score_record(record)
    assert result.quality_score <= 50
    assert result.status == "rejected"


def test_quality_score_penalizes_duplicate():
    record = normalize_record({"kaithi_script": KAITHI_SAMPLE, "hindi": HINDI_SAMPLE})
    result = score_record(record, is_duplicate=True)
    assert result.status == "rejected"
    assert result.is_duplicate is True


# ------------------------------------------------------------- orchestrator


def test_process_record_approves_valid_pair():
    result = process_record({"kaithi_script": KAITHI_SAMPLE, "kaithi_text": "", "hindi": HINDI_SAMPLE})
    assert result.status == "approved"
    assert result.aligned is not None
    assert result.aligned["output"] == HINDI_SAMPLE


def test_process_record_rejects_invalid_unicode():
    result = process_record({"kaithi_script": "plain latin text", "hindi": HINDI_SAMPLE})
    assert result.status == "rejected"
    assert result.aligned is None


def test_run_pipeline_aggregates_stats():
    records = [
        {"kaithi_script": KAITHI_SAMPLE, "hindi": HINDI_SAMPLE},
        {"kaithi_script": KAITHI_SAMPLE, "hindi": HINDI_SAMPLE},  # duplicate
        {"kaithi_script": "𑂩𑂰𑂧", "hindi": "राम"},
        {"kaithi_script": KAITHI_SAMPLE, "hindi": ""},  # missing hindi
    ]
    report = run_pipeline(records)
    assert report.total_records == 4
    assert report.duplicate_records == 1
    assert report.valid_records == 2
    assert report.rejected_records == 2
    assert len(report.approved_pairs) == 2


def test_run_pipeline_respects_existing_signatures():
    seed = DuplicateTracker()
    seed.add(KAITHI_SAMPLE, HINDI_SAMPLE)
    report = run_pipeline(
        [{"kaithi_script": KAITHI_SAMPLE, "hindi": HINDI_SAMPLE}],
        existing_signatures=seed.signatures,
    )
    assert report.duplicate_records == 1
    assert report.valid_records == 0


# ------------------------------------------------------- dataset generator


def test_split_records_80_10_10():
    records = [{"input": str(i), "output": str(i)} for i in range(100)]
    train, validation, test = split_records(records)
    assert len(train) == 80
    assert len(validation) == 10
    assert len(test) == 10


def test_split_records_tiny_set_all_train():
    records = [{"input": "a", "output": "b"}, {"input": "c", "output": "d"}]
    train, validation, test = split_records(records)
    assert len(train) == 2
    assert validation == []
    assert test == []


def test_generate_dataset_uploads_splits(temp_storage_root):
    from backend.services.storage import get_storage_service

    pairs = [{"instruction": "x", "input": str(i), "output": str(i)} for i in range(10)]
    generated = generate_dataset(pairs, version="testv1")

    assert generated.train_count == 8
    assert generated.validation_count == 1
    assert generated.test_count == 1

    storage = get_storage_service()
    train_data = storage.download(generated.train_path).decode("utf-8")
    first = json.loads(train_data.splitlines()[0])
    assert "input" in first and "output" in first
    assert "processed/datasets/testv1" in generated.train_path
