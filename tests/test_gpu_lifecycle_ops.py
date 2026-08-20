"""Tests for GPU sync, health monitoring, lifecycle APIs, and cost fields."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.gpu.domain import ProviderInstance, ProviderState
from backend.gpu.services.gpu_manager import GpuManager, _cost_fields
from backend.gpu.services.sync_service import GpuSyncService
from backend.models.database import get_db
from backend.models.gpu_instance import (
    GpuBootstrapStatus,
    GpuHealthStatus,
    GpuInstanceRecord,
    GpuInstanceStatus,
    GpuPurpose,
)


def _record(db_session, **kwargs) -> GpuInstanceRecord:
    row = GpuInstanceRecord(
        name="gpu-a",
        purpose=GpuPurpose.TRAINING,
        provider="digitalocean",
        instance_id="999",
        gpu_type="H100",
        ip_address="203.0.113.1",
        region="nyc3",
        hourly_cost=3.0,
        status=GpuInstanceStatus.READY,
        bootstrap_status=GpuBootstrapStatus.READY,
        gpu_ready_at=datetime.now(timezone.utc),
    )
    for key, value in kwargs.items():
        setattr(row, key, value)
    db_session.add(row)
    db_session.commit()
    db_session.refresh(row)
    return row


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


@patch("backend.gpu.services.sync_service.create_provider")
def test_sync_marks_terminated_when_cloud_missing(mock_create_provider, db_session):
    record = _record(db_session, status=GpuInstanceStatus.RUNNING)
    mock_driver = MagicMock()
    mock_create_provider.return_value = mock_driver
    mock_driver.get_instance_status.return_value = ProviderInstance(
        instance_id="999",
        provider="digitalocean",
        region="nyc3",
        instance_type="gpu-h100",
        state=ProviderState.TERMINATED,
        raw={"do_status": "archive"},
    )

    result = GpuSyncService().sync_instance(db_session, record.id)
    db_session.refresh(record)

    assert result["changes"].get("status") == "TERMINATED"
    assert record.status == GpuInstanceStatus.TERMINATED
    assert record.destroy_reason == "cloud_terminated"
    assert record.last_synced_at is not None
    assert record.provider_status_raw


@patch("backend.gpu.services.sync_service.create_provider")
def test_sync_updates_ip(mock_create_provider, db_session):
    record = _record(db_session, ip_address="1.1.1.1")
    mock_driver = MagicMock()
    mock_create_provider.return_value = mock_driver
    mock_driver.get_instance_status.return_value = ProviderInstance(
        instance_id="999",
        provider="digitalocean",
        region="nyc3",
        instance_type="gpu-h100",
        state=ProviderState.READY,
        public_ip="203.0.113.99",
        raw={"do_status": "active"},
    )

    GpuSyncService().sync_instance(db_session, record.id)
    db_session.refresh(record)
    assert record.ip_address == "203.0.113.99"


def test_cost_fields(db_session):
    record = _record(db_session)
    fields = _cost_fields(record)
    assert fields["running_time_seconds"] >= 0
    assert fields["estimated_cost"] >= 0
    assert "h" in fields["running_time_display"] or "m" in fields["running_time_display"]


def test_gpu_manager_to_dict_includes_lifecycle_fields(db_session):
    record = _record(
        db_session,
        health_status=GpuHealthStatus.HEALTHY,
        last_synced_at=datetime.now(timezone.utc),
    )
    payload = GpuManager().get_instance(db_session, record.id)
    assert payload["health_status"] == "HEALTHY"
    assert payload["last_synced_at"]
    assert payload["estimated_cost"] is not None
    assert payload["display_status"] == "READY"


@patch("backend.api.gpu_lifecycle._manager.sync_instance")
def test_sync_api_endpoint(mock_sync, gpu_api_client, db_session):
    record = _record(db_session)
    mock_sync.return_value = {"instance_id": record.id, "changes": {}}
    with patch.object(GpuManager, "get_instance", return_value={"id": record.id, "status": "READY"}):
        response = gpu_api_client.post(f"/api/gpu/{record.id}/sync")
    assert response.status_code == 200
    mock_sync.assert_called_once()


def test_instances_list_alias(gpu_api_client, db_session):
    _record(db_session)
    response = gpu_api_client.get("/api/gpu/instances")
    assert response.status_code == 200
    assert len(response.json()["instances"]) >= 1


@patch("backend.gpu.services.lifecycle_ops.GpuBootstrapService")
def test_health_monitor_persists_status(mock_bootstrap_cls, db_session):
    from backend.gpu.services.lifecycle_ops import GpuHealthMonitorService

    record = _record(db_session)
    mock_bootstrap_cls.return_value.health_check.return_value = {
        "status": "healthy",
        "cuda": True,
        "docker": True,
        "worker": True,
        "ssh": True,
    }
    health = GpuHealthMonitorService().check_instance(db_session, record.id)
    db_session.refresh(record)
    assert health["status"] == "healthy"
    assert record.health_status == GpuHealthStatus.HEALTHY
