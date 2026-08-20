"""Tests for DigitalOcean GPU droplet provider tag-permission fallback."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from backend.gpu.domain import GpuPurpose, GpuProviderError, SpawnRequest
from backend.gpu.providers.digitalocean_provider import DigitalOceanGpuProvider
from backend.gpu.domain import ProviderCredentials


def _provider() -> DigitalOceanGpuProvider:
    return DigitalOceanGpuProvider(
        ProviderCredentials(
            provider_name="digitalocean",
            api_token="test-token",
            region="blr1",
            extra={
                "ssh_key_id": "12345",
                "image": "ubuntu-22-04-x64",
                "ssh_username": "root",
            },
        )
    )


def test_create_instance_retries_without_tags_when_tag_create_forbidden():
    provider = _provider()
    request = SpawnRequest(
        instance_type="gpu-4000adax1-20gb",
        region="blr1",
        gpu_name="RTX 4000 Ada",
        purpose=GpuPurpose.TRAINING,
        ref="gpu-record-1",
    )
    droplet = {"id": 999, "status": "new", "region": {"slug": "blr1"}, "size_slug": "gpu-4000adax1-20gb", "networks": {"v4": []}}

    def fake_request(method, path, *, json_body=None, params=None):
        if method == "POST" and path == "/droplets":
            if json_body and json_body.get("tags"):
                raise GpuProviderError(
                    'DigitalOcean API error (403): {"message":"You are missing the required permission tag:create."}'
                )
            return {"droplet": droplet}
        raise AssertionError(f"Unexpected request {method} {path}")

    with patch.object(provider, "_request", side_effect=fake_request):
        instance = provider.create_instance(request)

    assert instance.instance_id == "999"
    assert instance.region == "blr1"


def test_list_instances_falls_back_to_name_prefix_when_tag_listing_forbidden():
    provider = _provider()

    def fake_request(method, path, *, json_body=None, params=None):
        if method == "GET" and path == "/droplets" and params and params.get("tag_name"):
            raise GpuProviderError(
                'DigitalOcean API error (403): {"message":"You are missing the required permission tag:read."}'
            )
        if method == "GET" and path == "/droplets":
            return {
                "droplets": [
                    {
                        "id": 111,
                        "name": "kaithi-gpu-abc",
                        "status": "active",
                        "region": {"slug": "blr1"},
                        "size_slug": "gpu-4000adax1-20gb",
                        "networks": {"v4": [{"type": "public", "ip_address": "1.2.3.4"}]},
                    },
                    {
                        "id": 222,
                        "name": "unrelated-droplet",
                        "status": "active",
                        "region": {"slug": "blr1"},
                        "size_slug": "s-1vcpu-1gb",
                        "networks": {"v4": []},
                    },
                ],
                "links": {},
            }
        raise AssertionError(f"Unexpected request {method} {path} {params}")

    with patch.object(provider, "_request", side_effect=fake_request):
        instances = provider.list_instances()

    assert len(instances) == 1
    assert instances[0].instance_id == "111"
