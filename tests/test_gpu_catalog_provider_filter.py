"""Tests for GPU catalog/pricing provider filtering and AWS catalog sync."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.gpu.services.aws_catalog_sync import AwsCatalogSyncService
from backend.models.database import get_db
from backend.services.cloud_provider_service import (
    CloudProviderService,
    normalize_catalog_provider_filter,
    normalize_compute_type_filter,
)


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


def test_normalize_catalog_provider_filter():
    assert normalize_catalog_provider_filter(None) is None
    assert normalize_catalog_provider_filter("") is None
    assert normalize_catalog_provider_filter("all") is None
    assert normalize_catalog_provider_filter("*") is None
    assert normalize_catalog_provider_filter("AWS") == "aws"
    assert normalize_catalog_provider_filter("digitalocean") == "digitalocean"
    assert normalize_catalog_provider_filter("google-cloud") == "google_cloud"
    assert normalize_catalog_provider_filter("gcp") == "google_cloud"


def test_list_gpu_catalog_filters_by_provider(db_session):
    service = CloudProviderService()
    service.ensure_providers(db_session)

    all_catalog = service.list_gpu_catalog(db_session)
    aws_catalog = service.list_gpu_catalog(db_session, provider_name="aws")
    do_catalog = service.list_gpu_catalog(db_session, provider_name="digitalocean")

    assert len(all_catalog) >= 1
    assert all(row["provider_name"] == "aws" for row in aws_catalog)
    assert all(row["provider_name"] == "digitalocean" for row in do_catalog)
    assert len(aws_catalog) + len(do_catalog) <= len(all_catalog)


def test_list_gpu_pricing_filters_by_provider(db_session):
    service = CloudProviderService()
    service.ensure_providers(db_session)

    pricing = service.list_gpu_pricing(db_session, provider_name="aws")
    assert pricing
    assert all(row["provider_name"] == "aws" for row in pricing)
    assert all("hourly_cost" in row for row in pricing)


def test_gpu_catalog_api_provider_filter(db_session, gpu_api_client):
    CloudProviderService().ensure_providers(db_session)

    all_response = gpu_api_client.get("/admin/cloud/gpu-catalog?provider=all")
    aws_response = gpu_api_client.get("/admin/cloud/gpu-catalog?provider=aws")
    do_response = gpu_api_client.get("/admin/cloud/gpu-catalog?provider=digitalocean")

    assert all_response.status_code == 200
    assert aws_response.status_code == 200
    assert do_response.status_code == 200

    all_providers = {row["provider_name"] for row in all_response.json()["gpus"]}
    aws_providers = {row["provider_name"] for row in aws_response.json()["gpus"]}
    do_providers = {row["provider_name"] for row in do_response.json()["gpus"]}

    assert len(all_providers) >= 2
    assert aws_providers == {"aws"}
    assert do_providers == {"digitalocean"}


def test_gpu_pricing_api_provider_filter(db_session, gpu_api_client):
    CloudProviderService().ensure_providers(db_session)

    response = gpu_api_client.get("/admin/cloud/gpu-pricing?provider=aws")
    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "aws"
    assert body["pricing"]
    assert all(row["provider_name"] == "aws" for row in body["pricing"])


def _configure_aws(db_session) -> None:
    service = CloudProviderService()
    service.ensure_providers(db_session)
    service.upsert_provider_credentials(
        db_session,
        provider_name="aws",
        credentials={
            "access_key": "AKIATEST",
            "secret_key": "secret",
            "ssh_private_key": "-----BEGIN OPENSSH PRIVATE KEY-----\ntest\n-----END OPENSSH PRIVATE KEY-----",
        },
        configuration={
            "region": "us-west-2",
            "ami_id": "ami-test",
            "subnet_id": "subnet-test",
            "security_group_id": "sg-test",
            "key_name": "kaithi-test",
        },
    )


def test_aws_catalog_sync_upserts_rows(db_session):
    service = CloudProviderService()
    providers = service.ensure_providers(db_session)
    aws = next(p for p in providers if p.provider_name == "aws")
    _configure_aws(db_session)
    db_session.refresh(aws)

    result = AwsCatalogSyncService().sync(db_session, provider_record=aws)
    assert result["status"] == "success"
    assert result["synced"] >= 1

    catalog = service.list_gpu_catalog(db_session, provider_name="aws")
    synced = [row for row in catalog if row["region"] == "us-west-2"]
    assert synced
    assert all(row["provider_name"] == "aws" for row in synced)


def test_aws_catalog_sync_endpoint(db_session, gpu_api_client):
    _configure_aws(db_session)

    response = gpu_api_client.post("/admin/cloud/gpu-catalog/sync?provider=aws")
    assert response.status_code == 200
    body = response.json()
    assert body["result"]["provider"] == "aws"
    assert body["gpus"]
    assert all(row["provider_name"] == "aws" for row in body["gpus"])
    assert any(row["region"] == "us-west-2" for row in body["gpus"])


def test_normalize_compute_type_filter():
    assert normalize_compute_type_filter(None) is None
    assert normalize_compute_type_filter("all") is None
    assert normalize_compute_type_filter("cpu_free_tier") == ["CPU_FREE_TIER"]
    assert normalize_compute_type_filter("free_tier") == ["CPU_FREE_TIER"]
    assert normalize_compute_type_filter("gpu") == ["GPU_PAID"]
    assert normalize_compute_type_filter("gpu_compute") == ["GPU_PAID"]
    assert normalize_compute_type_filter("cpu") == ["CPU_FREE_TIER", "CPU_PAID"]
    assert normalize_compute_type_filter("GPU_PAID") == ["GPU_PAID"]


def test_catalog_exposes_category_and_free_tier_fields(db_session):
    service = CloudProviderService()
    service.ensure_providers(db_session)

    aws_catalog = service.list_gpu_catalog(db_session, provider_name="aws")
    assert aws_catalog
    assert all("category" in row and "free_tier_eligible" in row for row in aws_catalog)

    free_tier = [row for row in aws_catalog if row["category"] == "CPU_FREE_TIER"]
    gpu_paid = [row for row in aws_catalog if row["category"] == "GPU_PAID"]
    assert free_tier, "expected at least one Free Tier CPU entry"
    assert gpu_paid, "expected at least one paid GPU entry"
    assert all(row["free_tier_eligible"] is True for row in free_tier)
    assert all(row["free_tier_eligible"] is False for row in gpu_paid)


def test_compute_type_filter_splits_cpu_and_gpu(db_session):
    service = CloudProviderService()
    service.ensure_providers(db_session)

    cpu_only = service.list_gpu_catalog(
        db_session, provider_name="aws", compute_type="cpu_free_tier"
    )
    gpu_only = service.list_gpu_catalog(
        db_session, provider_name="aws", compute_type="gpu"
    )

    assert cpu_only
    assert gpu_only
    assert all(row["category"] == "CPU_FREE_TIER" for row in cpu_only)
    assert all(row["category"] == "GPU_PAID" for row in gpu_only)


def test_aws_spawn_validation_by_category(db_session, monkeypatch):
    from backend.gpu.services import spawn_preflight
    from backend.gpu.services.gpu_manager import GpuManagerError

    service = CloudProviderService()
    service.ensure_providers(db_session)
    _configure_aws(db_session)

    class _StubDriver:
        def validate_connection(self):
            return {"ok": True, "message": "ok", "details": {}}

    monkeypatch.setattr(
        spawn_preflight, "create_provider", lambda *a, **k: _StubDriver()
    )

    catalog = service.list_gpu_catalog(db_session, provider_name="aws")
    gpu_entry = next(row for row in catalog if row["category"] == "GPU_PAID")
    free_tier_entry = next(row for row in catalog if row["category"] == "CPU_FREE_TIER")

    # GPU compute: must NOT apply Free Tier validation — passes.
    spawn_preflight.validate_gpu_spawn(
        db_session, provider_name="aws", catalog_id=gpu_entry["id"]
    )

    # Free Tier CPU with an eligible instance type — passes.
    spawn_preflight.validate_gpu_spawn(
        db_session, provider_name="aws", catalog_id=free_tier_entry["id"]
    )

    # Free Tier CPU but instance type overridden to a non-eligible type — rejected.
    with pytest.raises(GpuManagerError):
        spawn_preflight.validate_gpu_spawn(
            db_session,
            provider_name="aws",
            catalog_id=free_tier_entry["id"],
            instance_type="m5.large",
        )


def test_friendly_run_instances_error_maps_known_codes():
    from backend.gpu.providers.aws_provider import _friendly_run_instances_error

    class _FakeClientError(Exception):
        def __init__(self, code: str, message: str):
            super().__init__(message)
            self.response = {"Error": {"Code": code, "Message": message}}

    capacity = _friendly_run_instances_error(
        _FakeClientError("InsufficientInstanceCapacity", "no capacity")
    )
    assert "insufficient capacity" in capacity.lower()
    assert "InsufficientInstanceCapacity" in capacity

    quota = _friendly_run_instances_error(
        _FakeClientError("VcpuLimitExceeded", "quota")
    )
    assert "quota" in quota.lower()

    denied = _friendly_run_instances_error(
        _FakeClientError("UnauthorizedOperation", "nope")
    )
    assert "denied" in denied.lower()
