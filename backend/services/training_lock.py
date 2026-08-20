"""Distributed lock to ensure only one training job runs at a time."""

from __future__ import annotations

import logging
from typing import Optional

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)

LOCK_KEY = "kaithi:training:active_lock"
DEFAULT_TTL_SECONDS = 86_400


class TrainingLockService:
    """Redis-backed training lock with in-process fallback."""

    def __init__(self) -> None:
        self._fallback_lock: Optional[str] = None
        self._redis = None

    def _client(self):
        if self._redis is not None:
            return self._redis
        try:
            import redis

            settings = get_settings()
            self._redis = redis.Redis.from_url(settings.redis_url, decode_responses=True)
            self._redis.ping()
            return self._redis
        except Exception as exc:
            logger.warning("Redis lock unavailable (%s) — using in-process fallback.", exc)
            self._redis = False
            return None

    def acquire(self, job_id: str, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> bool:
        client = self._client()
        if client:
            acquired = client.set(LOCK_KEY, job_id, nx=True, ex=ttl_seconds)
            if acquired:
                logger.info("Acquired training lock for job %s", job_id)
                return True

            current = client.get(LOCK_KEY)
            if current == job_id:
                client.expire(LOCK_KEY, ttl_seconds)
                logger.info("Refreshed training lock for job %s", job_id)
                return True

            return False

        if self._fallback_lock is None:
            self._fallback_lock = job_id
            logger.info("Acquired in-process training lock for job %s", job_id)
            return True
        return self._fallback_lock == job_id

    def release(self, job_id: str) -> None:
        client = self._client()
        if client:
            current = client.get(LOCK_KEY)
            if current == job_id:
                client.delete(LOCK_KEY)
                logger.info("Released training lock for job %s", job_id)
            return

        if self._fallback_lock == job_id:
            self._fallback_lock = None
            logger.info("Released in-process training lock for job %s", job_id)

    def current_holder(self) -> Optional[str]:
        client = self._client()
        if client:
            return client.get(LOCK_KEY)
        return self._fallback_lock

    def is_locked(self) -> bool:
        return self.current_holder() is not None

    def force_clear(self) -> None:
        """Remove any held lock — used by tests and recovery tooling."""
        client = self._client()
        if client:
            client.delete(LOCK_KEY)
        self._fallback_lock = None


_lock_singleton: Optional[TrainingLockService] = None


def get_training_lock() -> TrainingLockService:
    global _lock_singleton
    if _lock_singleton is None:
        _lock_singleton = TrainingLockService()
    return _lock_singleton


def reset_training_lock() -> None:
    """Reset lock singleton and clear any persisted Redis lock."""
    global _lock_singleton
    if _lock_singleton is not None:
        _lock_singleton.force_clear()
    else:
        _clear_redis_lock_key()
    _lock_singleton = None


def _clear_redis_lock_key() -> None:
    try:
        import redis

        settings = get_settings()
        client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
        client.ping()
        client.delete(LOCK_KEY)
    except Exception:
        return
