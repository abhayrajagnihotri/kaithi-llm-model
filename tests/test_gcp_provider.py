"""Tests for Google Cloud GPU provider integration."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.gpu.domain import GpuPurpose, ProviderCredentials, SpawnRequest
from backend.gpu.providers.gcp_provider import GcpGpuProvider
from backend.gpu.services.gcp_api import GcpComputeClient, normalize_gcp_provider_name
from backend.gpu.services.gcp_catalog_sync import GcpCatalogSyncService
from backend.models.database import get_db
from backend.services.cloud_provider_service import CloudProviderService, normalize_catalog_provider_filter


@pytest.fixture
def gpu_api_app(db_session):
    from backend.api.cloud_gpu import router as cloud_gpu_router

    def override_db():
        yield db_session

    app = FastAPI()
    app.include_router(cloud_gpu_router)
    app.dependency_overrides[get_db] = override_db
    return app


@pytest.fixture
def gpu_api_client(gpu_api_app, admin_token):
    client = TestClient(gpu_api_app)
    client.cookies.set("kaithi_session", admin_token)
    return client


def _sample_service_account() -> str:
    return json.dumps(
        {
            "type": "service_account",
            "project_id": "kaithi-gpu-test",
            "private_key_id": "key123",
            "private_key": "-----BEGIN RSA PRIVATE KEY-----\nMIIBogIBAAJBAE\n-----END RSA PRIVATE KEY-----\n",
            "client_email": "gpu-worker@kaithi-gpu-test.iam.gserviceaccount.com",
            "client_id": "123456789",
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    )


def _sample_ssh_private_key() -> str:
    return "-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAABG5vbmUAAAAEbm9uZQAAAAAAAAABAAA\n-----END OPENSSH PRIVATE KEY-----"


def _configure_google_cloud(db_session) -> None:
    service = CloudProviderService()
    service.ensure_providers(db_session)
    service.upsert_provider_credentials(
        db_session,
        provider_name="google_cloud",
        credentials={
            "service_account_json": _sample_service_account(),
            "ssh_private_key": _sample_ssh_private_key(),
        },
        configuration={
            "project_id": "kaithi-gpu-test",
            "region": "us-central1",
            "zone": "us-central1-a",
        },
    )


def test_normalize_gcp_provider_aliases():
    assert normalize_catalog_provider_filter("google-cloud") == "google_cloud"
    assert normalize_catalog_provider_filter("gcp") == "google_cloud"
    assert normalize_gcp_provider_name("GCP") == "google_cloud"


def test_list_gpu_catalog_filters_google_cloud(db_session):
    service = CloudProviderService()
    service.ensure_providers(db_session)

    gcp_catalog = service.list_gpu_catalog(db_session, provider_name="google_cloud")
    assert gcp_catalog
    assert all(row["provider_name"] == "google_cloud" for row in gcp_catalog)


def test_list_gpu_pricing_filters_google_cloud(db_session):
    service = CloudProviderService()
    service.ensure_providers(db_session)

    pricing = service.list_gpu_pricing(db_session, provider_name="google_cloud")
    assert pricing
    assert all(row["provider_name"] == "google_cloud" for row in pricing)


@patch.object(GcpComputeClient, "validate_connection")
@patch.object(GcpComputeClient, "list_accelerator_types")
def test_gcp_catalog_sync_upserts_rows(mock_list, mock_validate, db_session):
    service = CloudProviderService()
    providers = service.ensure_providers(db_session)
    gcp = next(p for p in providers if p.provider_name == "google_cloud")
    _configure_google_cloud(db_session)
    db_session.refresh(gcp)

    mock_validate.return_value = {"ok": True, "message": "ok", "details": {}}
    mock_list.return_value = [
        {"name": "nvidia-tesla-t4"},
        {"name": "nvidia-l4"},
    ]

    result = GcpCatalogSyncService().sync(db_session, provider_record=gcp)
    assert result["status"] == "success"
    assert result["synced"] >= 1

    catalog = service.list_gpu_catalog(db_session, provider_name="google_cloud")
    assert catalog
    t4 = next(row for row in catalog if row["gpu_name"] == "NVIDIA T4")
    assert t4["availability"] is True


@patch("backend.gpu.providers.gcp_provider.GcpComputeClient")
def test_gcp_provider_create_instance(mock_client_cls):
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_client.accelerator_available.return_value = True
    mock_client.insert_instance.return_value = {"name": "op-123"}

    creds = ProviderCredentials(
        provider_name="google_cloud",
        region="us-central1",
        extra={
            "project_id": "kaithi-gpu-test",
            "zone": "us-central1-a",
            "service_account_json": _sample_service_account(),
            "ssh_private_key": _sample_ssh_private_key(),
            "ssh_username": "ubuntu",
        },
    )
    provider = GcpGpuProvider(creds)
    with patch("backend.gpu.providers.gcp_provider.ssh_public_key_from_private", return_value="ubuntu:ssh-rsa AAA"):
        instance = provider.create_instance(
            SpawnRequest(
                instance_type="n1-standard-4",
                region="us-central1-a",
                gpu_name="NVIDIA T4",
                purpose=GpuPurpose.TRAINING,
                ref="test-ref-001",
                extra={"accelerator_type": "nvidia-tesla-t4", "accelerator_count": 1},
            )
        )

    assert instance.instance_id
    assert instance.provider == "google_cloud"
    mock_client.insert_instance.assert_called_once()
    body = mock_client.insert_instance.call_args.args[0]
    assert body["guestAccelerators"][0]["acceleratorCount"] == 1


@patch("backend.gpu.providers.gcp_provider.GcpComputeClient")
def test_gcp_provider_create_cpu_instance(mock_client_cls):
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_client.insert_instance.return_value = {"name": "op-cpu-1"}

    creds = ProviderCredentials(
        provider_name="google_cloud",
        region="us-central1",
        extra={
            "project_id": "kaithi-gpu-test",
            "zone": "us-central1-a",
            "service_account_json": _sample_service_account(),
            "ssh_private_key": _sample_ssh_private_key(),
            "ssh_username": "ubuntu",
        },
    )
    provider = GcpGpuProvider(creds)
    with patch("backend.gpu.providers.gcp_provider.ssh_public_key_from_private", return_value="ubuntu:ssh-rsa AAA"):
        instance = provider.create_instance(
            SpawnRequest(
                instance_type="e2-micro",
                region="us-central1-a",
                gpu_name="CPU (Free Tier)",
                purpose=GpuPurpose.TRAINING,
                ref="test-ref-cpu-001",
                extra={"category": "CPU_FREE_TIER"},
            )
        )

    assert instance.instance_id
    mock_client.insert_instance.assert_called_once()
    body = mock_client.insert_instance.call_args.args[0]
    assert "guestAccelerators" not in body
    assert body["disks"][0]["initializeParams"]["diskSizeGb"] == "30"
    assert body["scheduling"]["onHostMaintenance"] == "MIGRATE"


def test_list_google_cloud_cpu_free_tier_catalog(db_session):
    service = CloudProviderService()
    service.ensure_providers(db_session)

    cpu_catalog = service.list_gpu_catalog(
        db_session,
        provider_name="google_cloud",
        compute_type="cpu_free_tier",
    )
    assert cpu_catalog
    assert all(row["provider_name"] == "google_cloud" for row in cpu_catalog)
    assert all(row["category"] == "CPU_FREE_TIER" for row in cpu_catalog)
    assert any(row["instance_type"] == "e2-micro" for row in cpu_catalog)


@patch.object(GcpComputeClient, "validate_connection")
@patch.object(GcpComputeClient, "check_gpu_quota_warning")
@patch.object(GcpComputeClient, "accelerator_available")
def test_gcp_cpu_spawn_preflight_skips_gpu_quota(
    mock_accel,
    mock_quota,
    mock_validate,
    db_session,
):
    from backend.gpu.services.spawn_preflight import validate_gpu_spawn

    service = CloudProviderService()
    service.ensure_providers(db_session)
    _configure_google_cloud(db_session)

    cpu_catalog = service.list_gpu_catalog(
        db_session,
        provider_name="google_cloud",
        compute_type="cpu_free_tier",
    )
    cpu_entry = next(row for row in cpu_catalog if row["instance_type"] == "e2-micro")

    mock_validate.return_value = {"ok": True, "message": "ok", "details": {}}
    mock_quota.return_value = "GPU quota may be exhausted"
    mock_accel.return_value = False

    validate_gpu_spawn(
        db_session,
        provider_name="google_cloud",
        catalog_id=cpu_entry["id"],
    )
    mock_quota.assert_not_called()


@patch("backend.gpu.providers.gcp_provider.GcpComputeClient")
def test_gcp_provider_validate_connection(mock_client_cls):
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_client.validate_connection.return_value = {
        "ok": True,
        "message": "Google Cloud credentials valid.",
        "details": {"project_id": "kaithi-gpu-test"},
    }

    creds = ProviderCredentials(
        provider_name="google_cloud",
        region="us-central1",
        extra={
            "project_id": "kaithi-gpu-test",
            "zone": "us-central1-a",
            "service_account_json": _sample_service_account(),
        },
    )
    result = GcpGpuProvider(creds).validate_connection()
    assert result["ok"] is True


@patch("backend.api.cloud_gpu.create_provider")
def test_google_cloud_status_endpoint(mock_create, db_session, gpu_api_client):
    _configure_google_cloud(db_session)
    mock_create.return_value.validate_connection.return_value = {
        "ok": True,
        "message": "Google Cloud credentials valid.",
        "details": {},
    }

    response = gpu_api_client.get("/admin/cloud/providers/google-cloud/status")
    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "google_cloud"
    assert body["configured"] is True
    assert body["validation"]["ok"] is True


@patch("backend.gpu.services.gcp_catalog_sync.GcpComputeClient")
def test_gcp_catalog_sync_endpoint(mock_client_cls, db_session, gpu_api_client):
    _configure_google_cloud(db_session)
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_client.validate_connection.return_value = {"ok": True, "message": "ok", "details": {}}
    mock_client.list_accelerator_types.return_value = [{"name": "nvidia-tesla-t4"}, {"name": "nvidia-l4"}]

    response = gpu_api_client.post("/admin/cloud/gpu-catalog/sync?provider=google_cloud")
    assert response.status_code == 200
    body = response.json()
    assert body["result"]["provider"] == "google_cloud"
    assert body["gpus"]
    assert all(row["provider_name"] == "google_cloud" for row in body["gpus"])


@patch("backend.api.cloud_gpu.create_provider")
def test_google_cloud_connect_endpoint(mock_create, db_session, gpu_api_client):
    mock_create.return_value.validate_connection.return_value = {
        "ok": True,
        "message": "Google Cloud credentials valid.",
        "details": {},
    }

    response = gpu_api_client.post(
        "/admin/cloud/providers/google-cloud/connect",
        json={
            "credentials": {
                "service_account_json": _sample_service_account(),
                "ssh_private_key": _sample_ssh_private_key(),
            },
            "configuration": {
                "project_id": "kaithi-gpu-test",
                "region": "us-central1",
                "zone": "us-central1-a",
            },
        },
    )
    assert response.status_code == 200
    providers = response.json()["providers"]
    assert any(p["provider_name"] == "google_cloud" for p in providers)
