"""Tests for MLOps admin workflow services."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from backend.models.gpu_configuration import GpuConfiguration, GpuConnectionStatus
from backend.services.credential_encryption import decrypt_secret, encrypt_secret
from backend.services.gpu_service import GpuService
from backend.services.model_download_service import ModelDownloadService


def test_credential_encryption_roundtrip():
    secret = "ssh-password-with-special-chars!@#"
    encrypted = encrypt_secret(secret)
    assert encrypted != secret
    assert decrypt_secret(encrypted) == secret


def test_gpu_service_upsert_and_local_status(db_session: Session):
    service = GpuService()
    config = service.upsert_config(
        db_session,
        config_id=None,
        name="Local Dev GPU",
        provider="local",
        host="localhost",
        is_default=True,
    )
    assert config.id
    assert config.is_default is True

    status = service.connect_gpu(db_session, config.id)
    assert status.simulation_mode is True or status.connected is True

    details = service.get_gpu_details(db_session, config.id)
    assert "config" in details
    assert "live_status" in details


def test_model_download_resolve_huggingface_id():
    service = ModelDownloadService()
    assert service.resolve_huggingface_id("llama-3.1-8b") == "meta-llama/Meta-Llama-3.1-8B-Instruct"
    with pytest.raises(Exception):
        service.resolve_huggingface_id("unknown-model-key")
