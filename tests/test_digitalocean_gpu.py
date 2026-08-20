"""Tests for DigitalOcean GPU catalog sync, pre-flight validation, and provider config."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.gpu.services.digitalocean_api import DigitalOceanApiClient, DigitalOceanSize
from backend.gpu.services.gpu_manager import GpuManagerError
from backend.gpu.services.spawn_preflight import validate_gpu_spawn
from backend.models.database import get_db
from backend.models.gpu_catalog import GpuCatalog
from backend.services.cloud_provider_service import CloudProviderService


def _configure_digitalocean(db_session) -> tuple[str, str]:
    service = CloudProviderService()
    providers = service.ensure_providers(db_session)
    do = next(p for p in providers if p.provider_name == "digitalocean")
    service.upsert_provider_credentials(
        db_session,
        provider_name="digitalocean",
        credentials={
            "api_token": "do-test-token",
            "ssh_private_key": "-----BEGIN OPENSSH PRIVATE KEY-----\ntest\n-----END OPENSSH PRIVATE KEY-----",
        },
        configuration={
            "ssh_key_id": "12345",
            "region": "nyc3",
        },
    )
    catalog = service.list_gpu_catalog(db_session, provider_name="digitalocean")
    entry_id = catalog[0]["id"] if catalog else ""
    return do.id, entry_id


@pytest.fixture
def gpu_api_app(db_session):
    from backend.api.cloud_gpu import router as cloud_gpu_router
    from backend.api.gpu_lifecycle import router as gpu_router

    def override_db():
        yield db_session

    app = FastAPI()
    app.include_router(cloud_gpu_router)
    app.include_router(gpu_router, prefix="/api")
    app.dependency_overrides[get_db] = override_db
    return app


@pytest.fixture
def gpu_api_client(gpu_api_app, admin_token):
    client = TestClient(gpu_api_app)
    client.cookies.set("kaithi_session", admin_token)
    return client


def test_list_providers_uses_db_credentials_not_env(db_session, gpu_api_client, monkeypatch):
    monkeypatch.delenv("DO_TOKEN", raising=False)
    monkeypatch.setenv("DO_TOKEN", "")
    from backend.config.settings import get_settings

    get_settings.cache_clear()

    response = gpu_api_client.get("/api/gpu/providers")
    assert response.status_code == 200
    providers = {item["provider"]: item["configured"] for item in response.json()["providers"]}
    assert providers["digitalocean"] is False

    _configure_digitalocean(db_session)
    response = gpu_api_client.get("/api/gpu/providers")
    assert response.status_code == 200
    providers = {item["provider"]: item["configured"] for item in response.json()["providers"]}
    assert providers["digitalocean"] is True


@patch("backend.gpu.services.digitalocean_catalog_sync.DigitalOceanApiClient")
def test_catalog_sync_upserts_gpu_rows(mock_client_cls, db_session, gpu_api_client):
    _configure_digitalocean(db_session)
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_client.validate_token.return_value = {"ok": True, "message": "ok", "details": {}}
    mock_client.list_gpu_sizes.return_value = [
        DigitalOceanSize(
            slug="gpu-h100x1-80gb",
            description="H100 GPU",
            vcpus=20,
            memory_mb=245760,
            disk_gb=720,
            price_hourly=3.39,
            regions=("nyc3", "tor1"),
            gpu_name="NVIDIA H100",
            vram_gb=80.0,
        )
    ]

    response = gpu_api_client.post("/admin/cloud/gpu-catalog/sync?provider=digitalocean")
    assert response.status_code == 200
    body = response.json()
    assert body["result"]["status"] == "success"
    assert body["result"]["gpu_size_count"] == 1
    assert len(body["gpus"]) == 2

    synced = [g for g in body["gpus"] if g.get("external_sku_id") == "gpu-h100x1-80gb"]
    assert len(synced) == 2
    assert all(g["last_synced_at"] for g in synced)
    assert all(g["availability"] for g in synced)


@patch("backend.gpu.services.digitalocean_catalog_sync.DigitalOceanApiClient")
def test_catalog_sync_preserves_seeded_rows_when_provider_returns_empty(
    mock_client_cls, db_session, gpu_api_client
):
    _configure_digitalocean(db_session)
    seeded_before = CloudProviderService().list_gpu_catalog(
        db_session, provider_name="digitalocean"
    )
    assert len(seeded_before) >= 1

    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_client.validate_token.return_value = {"ok": True, "message": "ok", "details": {}}
    mock_client.list_gpu_sizes.return_value = []

    response = gpu_api_client.post("/admin/cloud/gpu-catalog/sync?provider=digitalocean")
    assert response.status_code == 200
    body = response.json()
    assert body["result"]["status"] == "warning"
    assert body["result"]["synced"] == 0
    assert body["result"]["preserved_existing"] is True
    assert len(body["gpus"]) == len(seeded_before)
    assert all(g["availability"] for g in body["gpus"])


@patch("backend.gpu.services.digitalocean_catalog_sync.DigitalOceanApiClient")
def test_catalog_sync_uses_configured_region_when_do_sizes_have_no_regions(
    mock_client_cls, db_session, gpu_api_client
):
    _configure_digitalocean(db_session)
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_client.validate_token.return_value = {"ok": True, "message": "ok", "details": {}}
    mock_client.list_gpu_sizes.return_value = [
        DigitalOceanSize(
            slug="gpu-h100x1-80gb",
            description="H100 GPU",
            vcpus=20,
            memory_mb=245760,
            disk_gb=720,
            price_hourly=3.39,
            regions=(),
            gpu_name="NVIDIA H100",
            vram_gb=80.0,
        ),
        DigitalOceanSize(
            slug="gpu-l40sx1-48gb",
            description="L40S GPU",
            vcpus=8,
            memory_mb=65536,
            disk_gb=500,
            price_hourly=1.57,
            regions=(),
            gpu_name="NVIDIA L40S",
            vram_gb=48.0,
        ),
    ]

    response = gpu_api_client.post("/admin/cloud/gpu-catalog/sync?provider=digitalocean")
    assert response.status_code == 200
    body = response.json()
    assert body["result"]["status"] == "success"
    assert body["result"]["catalog_update_count"] == 2
    assert len(body["gpus"]) >= 2
    assert all(g["region"] == "nyc3" for g in body["gpus"] if g.get("external_sku_id"))
    assert all(g["availability"] for g in body["gpus"])


def test_size_available_in_region_uses_configured_region_when_do_omits_regions():
    client = DigitalOceanApiClient("test-token")
    size = DigitalOceanSize(
        slug="gpu-h100x1-80gb",
        description="H100 GPU",
        vcpus=20,
        memory_mb=245760,
        disk_gb=720,
        price_hourly=3.39,
        regions=(),
        gpu_name="NVIDIA H100",
        vram_gb=80.0,
    )
    with patch.object(client, "list_gpu_sizes", return_value=[size]):
        assert client.size_available_in_region(
            "gpu-h100x1-80gb", "blr1", default_region="blr1"
        )
        assert not client.size_available_in_region(
            "gpu-h100x1-80gb", "sfo3", default_region="blr1"
        )


@patch("backend.gpu.services.spawn_preflight.DigitalOceanApiClient")
def test_preflight_rejects_region_mismatch(mock_client_cls, db_session):
    _, catalog_id = _configure_digitalocean(db_session)
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_client.validate_token.return_value = {"ok": True, "message": "ok", "details": {}}
    mock_client.get_size.return_value = DigitalOceanSize(
        slug="gpu-h100x1-80gb",
        description="H100 GPU",
        vcpus=20,
        memory_mb=245760,
        disk_gb=720,
        price_hourly=3.39,
        regions=("nyc3",),
        gpu_name="NVIDIA H100",
        vram_gb=80.0,
    )
    mock_client.size_available_in_region.return_value = False
    mock_client.ssh_key_exists.return_value = True

    entry = db_session.get(GpuCatalog, catalog_id)
    entry.external_sku_id = "gpu-h100x1-80gb"
    entry.instance_type = "gpu-h100x1-80gb"
    entry.region = "sfo3"
    db_session.commit()

    with pytest.raises(GpuManagerError, match="GPU size not available in selected region"):
        validate_gpu_spawn(
            db_session,
            provider_name="digitalocean",
            catalog_id=catalog_id,
        )


@patch("backend.gpu.services.spawn_preflight.DigitalOceanApiClient")
def test_preflight_rejects_missing_ssh_key(mock_client_cls, db_session):
    _, catalog_id = _configure_digitalocean(db_session)
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_client.validate_token.return_value = {"ok": True, "message": "ok", "details": {}}
    mock_client.get_size.return_value = DigitalOceanSize(
        slug="gpu-h100x1-80gb",
        description="H100 GPU",
        vcpus=20,
        memory_mb=245760,
        disk_gb=720,
        price_hourly=3.39,
        regions=("nyc3",),
        gpu_name="NVIDIA H100",
        vram_gb=80.0,
    )
    mock_client.size_available_in_region.return_value = True
    mock_client.ssh_key_exists.return_value = False

    entry = db_session.get(GpuCatalog, catalog_id)
    entry.external_sku_id = "gpu-h100x1-80gb"
    entry.instance_type = "gpu-h100x1-80gb"
    entry.region = "nyc3"
    db_session.commit()

    with pytest.raises(GpuManagerError, match="SSH key not found"):
        validate_gpu_spawn(
            db_session,
            provider_name="digitalocean",
            catalog_id=catalog_id,
        )


@patch("backend.gpu.services.spawn_preflight.DigitalOceanApiClient")
def test_preflight_rejects_invalid_token(mock_client_cls, db_session):
    _configure_digitalocean(db_session)
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_client.validate_token.return_value = {
        "ok": False,
        "message": "DigitalOcean credentials invalid.",
        "details": {},
    }

    with pytest.raises(GpuManagerError, match="DigitalOcean credentials invalid"):
        validate_gpu_spawn(
            db_session,
            provider_name="digitalocean",
            instance_type="gpu-h100x1-80gb",
            region="nyc3",
        )


@patch("backend.api.cloud_gpu.DigitalOceanApiClient")
def test_gpu_regions_endpoint(mock_client_cls, db_session, gpu_api_client):
    _configure_digitalocean(db_session)
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_client.regions_with_gpu_availability.return_value = {
        "regions": [
            {
                "slug": "nyc3",
                "name": "New York 3",
                "available": True,
                "gpu_sizes": ["gpu-h100x1-80gb"],
            }
        ],
        "sizes": [
            {
                "external_sku_id": "gpu-h100x1-80gb",
                "instance_type": "gpu-h100x1-80gb",
                "regions": ["nyc3"],
            }
        ],
    }

    response = gpu_api_client.get("/admin/cloud/gpu-regions?provider=digitalocean")
    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "digitalocean"
    assert len(body["regions"]) == 1
    assert body["regions"][0]["slug"] == "nyc3"


@patch("backend.gpu.services.spawn_preflight.DigitalOceanApiClient")
def test_validate_ssh_key_endpoint(mock_client_cls, db_session, gpu_api_client):
    _configure_digitalocean(db_session)
    mock_client = MagicMock()
    mock_client_cls.return_value = mock_client
    mock_client.validate_token.return_value = {"ok": True, "message": "ok", "details": {}}
    mock_client.ssh_key_exists.return_value = True

    response = gpu_api_client.post("/admin/cloud/providers/digitalocean/validate-ssh-key")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert "SSH key found" in body["message"]


@patch("backend.api.gpu_lifecycle.validate_gpu_spawn")
@patch("backend.api.gpu_lifecycle._manager.spawn")
def test_create_gpu_runs_preflight_before_spawn(mock_spawn, mock_preflight, gpu_api_client, db_session):
    _configure_digitalocean(db_session)
    mock_spawn.return_value = {"id": "gpu-1", "status": "PROVISIONING"}

    response = gpu_api_client.post(
        "/api/gpu/create",
        json={
            "provider": "digitalocean",
            "catalog_id": "missing",
            "purpose": "TRAINING",
        },
    )
    assert response.status_code == 201
    mock_preflight.assert_called_once()
    mock_spawn.assert_called_once()
