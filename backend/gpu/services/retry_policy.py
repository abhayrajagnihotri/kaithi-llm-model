"""Exponential backoff helpers for GPU cloud operations."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

# Attempt 1: 10s, Attempt 2: 30s, Attempt 3: 120s
BACKOFF_SECONDS = (10, 30, 120)


def exponential_backoff_delay(retry_index: int) -> int:
    """Return countdown seconds for Celery retry (0-based retry index)."""
    if retry_index < 0:
        return BACKOFF_SECONDS[0]
    if retry_index >= len(BACKOFF_SECONDS):
        return BACKOFF_SECONDS[-1]
    return BACKOFF_SECONDS[retry_index]


def next_retry_at(retry_index: int) -> datetime:
    return datetime.now(timezone.utc) + timedelta(seconds=exponential_backoff_delay(retry_index))


def is_transient_cloud_error(message: str) -> bool:
    lowered = (message or "").lower()
    markers = (
        "timed out",
        "timeout",
        "connection refused",
        "connection reset",
        "temporarily unavailable",
        "no route to host",
        "network is unreachable",
        "rate limit",
        "throttl",
        "503",
        "502",
        "429",
        "ssh command failed (exit 255)",
    )
    return any(marker in lowered for marker in markers)
