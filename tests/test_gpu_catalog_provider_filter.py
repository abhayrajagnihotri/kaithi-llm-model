"""Tests for GPU catalog/pricing provider filtering and AWS catalog sync."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.gpu.services.aws_catalog_sync import AwsCatalogSyncService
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
