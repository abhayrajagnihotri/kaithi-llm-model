"""Tests for GPU bootstrap workflow."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.gpu.services.bootstrap_service import (
    BootstrapPermanentError,
    GpuBootstrapService,
    bootstrap_progress,
)
from backend.models.database import get_db
from backend.models.gpu_instance import (
    GpuBootstrapStatus,
    GpuInstanceRecord,
    GpuInstanceStatus,
    GpuPurpose,
)


def _gpu_record(db_session, **overrides) -> GpuInstanceRecord:
    record = GpuInstanceRecord(
        name="test-gpu",
        purpose=GpuPurpose.TRAINING,
        provider="digitalocean",
        instance_id="12345",
        gpu_type="NVIDIA H100",
        ip_address="203.0.113.10",
        region="nyc3",
        status=GpuInstanceStatus.BOOTING,
        bootstrap_status=GpuBootstrapStatus.CREATED,
        bootstrap_step="Queued",
    )
    for key, value in overrides.items():
        setattr(record, key, value)
    db_session.add(record)
    db_session.commit()
    db_session.refresh(record)
    return record


@pytest.fixture
def gpu_api_app(db_session):
    from backend.api.gpu_lifecycle import router as gpu_router

    def override_db():
        yield db_session

    app = FastAPI()
    app.include_router(gpu_router, prefix="/api")
    app.dependency_overrides[get_db] = override_db
    return app


@pytest.fixture
def gpu_api_client(gpu_api_app, admin_token):
    client = TestClient(gpu_api_app)
    client.cookies.set("kaithi_session", admin_token)
    return client


def test_bootstrap_progress_mapping():
    record = GpuInstanceRecord(
        provider="digitalocean",
        instance_id="1",
        gpu_type="H100",
        status=GpuInstanceStatus.BOOTING,
        bootstrap_status=GpuBootstrapStatus.INSTALLING_DOCKER,
    )
    assert bootstrap_progress(record) == 65


@patch("backend.gpu.services.bootstrap_service.create_provider")
@patch("backend.gpu.services.bootstrap_service.prov.run_ssh")
def test_bootstrap_marks_ready(mock_run_ssh, mock_create_provider, db_session):
    record = _gpu_record(db_session)
    mock_create_provider.return_value = MagicMock(
        creds=MagicMock(extra={"ssh_username": "root", "ssh_private_key": "key"})
    )
    mock_run_ssh.return_value = "NVIDIA H100 80GB"

    GpuBootstrapService().run(db_session, record.id)

    db_session.refresh(record)
    assert record.bootstrap_status == GpuBootstrapStatus.READY
    assert record.status == GpuInstanceStatus.READY
    assert record.gpu_ready_at is not None
    assert record.failure_reason is None


@patch("backend.gpu.services.bootstrap_service.create_provider")
@patch("backend.gpu.services.bootstrap_service.prov.run_ssh")
def test_bootstrap_fails_on_gpu_verify(mock_run_ssh, mock_create_provider, db_session):
    record = _gpu_record(db_session)
    mock_create_provider.return_value = MagicMock(
        creds=MagicMock(extra={"ssh_username": "root", "ssh_private_key": "key"})
    )

    def side_effect(**kwargs):
        cmd = kwargs.get("command", "")
        if "nvidia-smi" in cmd and "query-gpu" not in cmd:
            raise Exception("nvidia-smi not found")
        return "ok"

    mock_run_ssh.side_effect = side_effect

    with pytest.raises(BootstrapPermanentError):
        GpuBootstrapService().run(db_session, record.id)

    db_session.refresh(record)
    assert record.bootstrap_status == GpuBootstrapStatus.FAILED
    assert record.failure_reason


@patch("backend.gpu.services.bootstrap_service.create_provider")
@patch("backend.gpu.services.bootstrap_service.prov.run_ssh")
def test_health_check_ready_instance(mock_run_ssh, mock_create_provider, db_session):
    record = _gpu_record(
        db_session,
        status=GpuInstanceStatus.READY,
        bootstrap_status=GpuBootstrapStatus.READY,
        gpu_ready_at=datetime.now(timezone.utc),
    )
    mock_create_provider.return_value = MagicMock(
        creds=MagicMock(extra={"ssh_username": "root", "ssh_private_key": "key"})
    )

    def side_effect(**kwargs):
        cmd = kwargs.get("command", "")
        if "nvidia-smi --query-gpu=name" in cmd:
            return "NVIDIA H100 80GB"
        if "systemctl is-active docker" in cmd:
            return "active"
        if "docker ps --filter name=kaithi-training-worker" in cmd:
            return "Up 2 minutes"
        return "ok"

    mock_run_ssh.side_effect = side_effect
    health = GpuBootstrapService().health_check(db_session, record.id)
    assert health["status"] == "healthy"
    assert health["cuda"] is True
    assert health["docker"] is True
    assert health["worker"] is True


def test_health_endpoint_bootstrapping(db_session, gpu_api_client):
    record = _gpu_record(
        db_session,
        bootstrap_status=GpuBootstrapStatus.INSTALLING_DOCKER,
        bootstrap_step="Installing Docker",
    )
    response = gpu_api_client.get(f"/api/gpu/{record.id}/health")
    assert response.status_code == 200
    body = response.json()
    assert body["health"]["status"] == "bootstrapping"


@patch("backend.api.gpu_lifecycle._manager.retry_bootstrap")
def test_retry_bootstrap_endpoint(mock_retry, gpu_api_client, db_session):
    record = _gpu_record(db_session, bootstrap_status=GpuBootstrapStatus.FAILED)
    mock_retry.return_value = {
        "id": record.id,
        "status": "BOOTING",
        "bootstrap_status": "CREATED",
        "instance_id": record.instance_id,
        "gpu_type": record.gpu_type,
        "provider": record.provider,
    }
    response = gpu_api_client.post(f"/api/gpu/{record.id}/bootstrap/retry")
    assert response.status_code == 200
    mock_retry.assert_called_once()


@patch("backend.gpu.services.worker_env.get_settings")
def test_worker_env_includes_spaces_vars(mock_settings):
    mock_settings.return_value = MagicMock(
        s3_access_key="access",
        s3_secret_key="secret",
        s3_bucket="kaithi-bucket",
        s3_region="nyc3",
        s3_endpoint="https://nyc3.digitaloceanspaces.com",
        resolved_storage_backend="s3",
    )
    from backend.gpu.services.worker_env import build_training_worker_env

    env = build_training_worker_env(purpose="TRAINING", provider="digitalocean")
    assert env["SPACE_ACCESS_KEY"] == "access"
    assert env["SPACE_SECRET_KEY"] == "secret"
    assert env["SPACE_BUCKET"] == "kaithi-bucket"
    assert env["SPACE_REGION"] == "nyc3"
    assert env["MODEL_PATH"]
    assert env["DATASET_PATH"]
