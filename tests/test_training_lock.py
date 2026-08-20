"""Training lock behavior tests — mirrors CI Redis-backed environment."""

from __future__ import annotations

from unittest.mock import MagicMock

import backend.services.training_lock as lock_module
from backend.services.training_lock import (
    DEFAULT_TTL_SECONDS,
    LOCK_KEY,
    TrainingLockService,
    reset_training_lock,
)


def setup_function() -> None:
    reset_training_lock()


def teardown_function() -> None:
    reset_training_lock()


def test_redis_lock_is_reentrant_for_same_job():
    mock_client = MagicMock()
    mock_client.set.return_value = False
    mock_client.get.return_value = "job-123"

    service = TrainingLockService()
    service._redis = mock_client

    assert service.acquire("job-123") is True
    mock_client.expire.assert_called_once_with(LOCK_KEY, DEFAULT_TTL_SECONDS)


def test_redis_lock_blocks_different_job():
    mock_client = MagicMock()
    mock_client.set.return_value = False
    mock_client.get.return_value = "job-123"

    service = TrainingLockService()
    service._redis = mock_client

    assert service.acquire("job-456") is False


def test_reset_training_lock_clears_redis_key():
    mock_client = MagicMock()

    service = TrainingLockService()
    service._redis = mock_client
    lock_module._lock_singleton = service

    reset_training_lock()

    mock_client.delete.assert_called_with(LOCK_KEY)
    assert lock_module._lock_singleton is None
