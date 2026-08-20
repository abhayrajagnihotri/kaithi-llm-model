"""Classify training failures for automatic retry policy."""

from __future__ import annotations

PERMANENT_MARKERS = (
    "dataset missing required",
    "dataset version",
    "invalid json",
    "invalid configuration",
    "not ready",
    "gpu unavailable",
    "no gpu selected",
    "cannot accept training",
    "not ready for training",
    "missing train",
    "missing required",
    "invalid training status",
    "cancelled",
)

TRANSIENT_MARKERS = (
    "storage",
    "network",
    "timeout",
    "connection reset",
    "connection refused",
    "worker",
    "temporarily",
    "503",
    "502",
    "504",
    "download failed",
    "upload failed",
)


def is_permanent_training_failure(error: str | None) -> bool:
    if not error:
        return False
    lowered = error.lower()
    return any(marker in lowered for marker in PERMANENT_MARKERS)


def is_retryable_training_failure(error: str | None) -> bool:
    if not error:
        return False
    if is_permanent_training_failure(error):
        return False
    lowered = error.lower()
    return any(marker in lowered for marker in TRANSIENT_MARKERS)
