"""Encrypt/decrypt sensitive credentials at rest using Fernet."""

from __future__ import annotations

import base64
import hashlib
import logging
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)


@lru_cache
def _get_fernet() -> Fernet:
    settings = get_settings()
    key_material = (
        settings.credential_encryption_key
        or settings.auth_secret
        or "kaithi-default-encryption-key"
    )
    digest = hashlib.sha256(key_material.encode("utf-8")).digest()
    fernet_key = base64.urlsafe_b64encode(digest)
    return Fernet(fernet_key)


def encrypt_secret(plaintext: str | None) -> str | None:
    if not plaintext:
        return None
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str | None) -> str | None:
    if not ciphertext:
        return None
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        logger.error("Failed to decrypt credential — invalid token or key rotation needed.")
        return None


def clear_encryption_cache() -> None:
    _get_fernet.cache_clear()
