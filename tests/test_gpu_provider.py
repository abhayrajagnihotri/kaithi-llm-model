"""Tests for GPU provider abstraction and orchestration."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from backend.config.settings import get_settings
from backend.services.gpu_orchestrator import GpuOrchestratorService
from backend.services.gpu_provider.base import GpuInstance, GpuInstanceState
from backend.services.gpu_provider.factory import (
    get_gpu_provider,
    get_gpu_provider_info,
    is_gpu_provider_configured,
    reset_gpu_provider,
)
from backend.services.gpu_provider.local import LocalGpuProvider


@pytest.fixture(autouse=True)
def reset_provider_cache():
    reset_gpu_provider()
    get_settings.cache_clear()
    yield
    reset_gpu_provider()
    get_settings.cache_clear()


def test_factory_defaults_to_local(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "local")
    provider = get_gpu_provider()
    assert isinstance(provider, LocalGpuProvider)


def test_factory_unknown_provider_raises(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "unknown-cloud")
    with pytest.raises(ValueError, match="Unknown GPU_PROVIDER"):
        get_gpu_provider()


def test_factory_selects_digitalocean(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "digitalocean")
    monkeypatch.setenv("DO_TOKEN", "fake-token")
    monkeypatch.setenv("DO_REGION", "nyc3")
    monkeypatch.setenv("DO_GPU_SIZE", "gpu-h100x1-80gb")

    from backend.services.gpu_provider.digitalocean import DigitalOceanGpuProvider

    provider = get_gpu_provider()
    assert isinstance(provider, DigitalOceanGpuProvider)
    assert provider.provider_name == "digitalocean"


def test_factory_selects_aws(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "aws")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "fake-key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "fake-secret")

    from backend.services.gpu_provider.aws import AwsGpuProvider

    provider = get_gpu_provider()
    assert isinstance(provider, AwsGpuProvider)
    assert provider.provider_name == "aws"


def test_provider_info_local(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "local")
    assert get_gpu_provider_info() == {"provider": "local", "configured": True}


def test_provider_info_digitalocean_configured(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "digitalocean")
    monkeypatch.setenv("DO_TOKEN", "fake-token")
    info = get_gpu_provider_info()
    assert info == {"provider": "digitalocean", "configured": True}


def test_provider_info_digitalocean_not_configured(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "digitalocean")
    monkeypatch.delenv("DO_TOKEN", raising=False)
    info = get_gpu_provider_info()
    assert info == {"provider": "digitalocean", "configured": False}


def test_provider_info_aws_configured(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "aws")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "fake-key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "fake-secret")
    info = get_gpu_provider_info()
    assert info == {"provider": "aws", "configured": True}


def test_provider_info_invalid_provider(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "gcp")
    assert get_gpu_provider_info() == {"provider": "gcp", "configured": False}


def test_is_gpu_provider_configured_helper(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "local")
    settings = get_settings()
    assert is_gpu_provider_configured("local", settings) is True
    assert is_gpu_provider_configured("digitalocean", settings) is False


def test_gpu_provider_api_local(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "local")

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from backend.api.gpu import router as gpu_router

    app = FastAPI()
    app.include_router(gpu_router, prefix="/api")
    client = TestClient(app)

    response = client.get("/api/gpu/provider")
    assert response.status_code == 200
    assert response.json() == {"provider": "local", "configured": True}


def test_gpu_provider_api_digitalocean(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "digitalocean")
    monkeypatch.setenv("DO_TOKEN", "fake-token")

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from backend.api.gpu import router as gpu_router

    app = FastAPI()
    app.include_router(gpu_router, prefix="/api")
    client = TestClient(app)

    response = client.get("/api/gpu/provider")
    assert response.status_code == 200
    assert response.json() == {"provider": "digitalocean", "configured": True}


def test_gpu_provider_api_aws(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "aws")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "fake-key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "fake-secret")

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from backend.api.gpu import router as gpu_router

    app = FastAPI()
    app.include_router(gpu_router, prefix="/api")
    client = TestClient(app)

    response = client.get("/api/gpu/provider")
    assert response.status_code == 200
    assert response.json() == {"provider": "aws", "configured": True}


def test_gpu_provider_api_invalid_provider(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "unknown-cloud")

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from backend.api.gpu import router as gpu_router

    app = FastAPI()
    app.include_router(gpu_router, prefix="/api")
    client = TestClient(app)

    response = client.get("/api/gpu/provider")
    assert response.status_code == 422
    assert "Unknown GPU_PROVIDER" in response.json()["detail"]


def test_local_provider_dispatches_celery(monkeypatch):
    dispatched: list[str] = []

    monkeypatch.setattr(
        "backend.workers.gpu_training_tasks.run_gpu_training_job.delay",
        lambda job_id: dispatched.append(job_id),
    )

    provider = LocalGpuProvider()
    instance = provider.create_gpu_instance()
    provider.submit_training_job("job-123", instance)

    assert dispatched == ["job-123"]
    assert instance.state == GpuInstanceState.READY


def test_orchestrator_local_dispatch(monkeypatch):
    dispatched: list[str] = []

    monkeypatch.setenv("GPU_PROVIDER", "local")
    monkeypatch.setattr(
        "backend.workers.gpu_training_tasks.run_gpu_training_job.delay",
        lambda job_id: dispatched.append(job_id),
    )

    GpuOrchestratorService().dispatch_training("job-abc")
    assert dispatched == ["job-abc"]


def test_orchestrator_cloud_provisions_before_dispatch(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "digitalocean")
    monkeypatch.setenv("DO_TOKEN", "test-token")
    monkeypatch.setenv("DO_SSH_KEY_ID", "12345")

    mock_instance = GpuInstance(
        instance_id="999",
        provider="digitalocean",
        region="nyc3",
        size="gpu-h100x1-80gb",
        state=GpuInstanceState.READY,
        public_ip="203.0.113.10",
    )

    mock_provider = MagicMock()
    mock_provider.provider_name = "digitalocean"
    mock_provider.create_gpu_instance.return_value = mock_instance
    mock_provider.configure_environment.return_value = {"TRAINING_JOB_ID": "job-xyz"}

    dispatched: list[str] = []
    mock_provider.submit_training_job.side_effect = (
        lambda job_id, _instance: dispatched.append(job_id)
    )

    orchestrator = GpuOrchestratorService(provider=mock_provider)
    orchestrator.dispatch_training("job-xyz")

    mock_provider.create_gpu_instance.assert_called_once()
    mock_provider.deploy_training_worker.assert_called_once()
    mock_provider.submit_training_job.assert_called_once_with("job-xyz", mock_instance)
    assert dispatched == ["job-xyz"]


def test_digitalocean_provider_requires_token(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "digitalocean")
    monkeypatch.delenv("DO_TOKEN", raising=False)

    from backend.services.gpu_provider.digitalocean import DigitalOceanGpuProvider

    provider = DigitalOceanGpuProvider()
    with pytest.raises(RuntimeError, match="DO_TOKEN"):
        provider.create_gpu_instance()


def test_aws_provider_requires_credentials(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "aws")
    monkeypatch.delenv("AWS_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("AWS_SECRET_ACCESS_KEY", raising=False)
    get_settings.cache_clear()

    from backend.services.gpu_provider.aws import AwsGpuProvider

    provider = AwsGpuProvider()
    with pytest.raises(RuntimeError, match="AWS_ACCESS_KEY_ID"):
        provider.create_gpu_instance()


def test_aws_provider_requires_ami_and_network(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "aws")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret")
    monkeypatch.delenv("AWS_GPU_AMI_ID", raising=False)
    monkeypatch.delenv("AWS_SUBNET_ID", raising=False)
    monkeypatch.delenv("AWS_SECURITY_GROUP_ID", raising=False)
    get_settings.cache_clear()

    from backend.services.gpu_provider.aws import AwsGpuProvider

    provider = AwsGpuProvider()
    with pytest.raises(RuntimeError, match="AWS_GPU_AMI_ID"):
        provider.create_gpu_instance()

    monkeypatch.setenv("AWS_GPU_AMI_ID", "ami-12345")
    get_settings.cache_clear()
    provider = AwsGpuProvider()
    with pytest.raises(RuntimeError, match="AWS_SUBNET_ID"):
        provider.create_gpu_instance()

    monkeypatch.setenv("AWS_SUBNET_ID", "subnet-abc")
    get_settings.cache_clear()
    provider = AwsGpuProvider()
    with pytest.raises(RuntimeError, match="AWS_SECURITY_GROUP_ID"):
        provider.create_gpu_instance()


def test_aws_provider_creates_instance(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "aws")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret")
    monkeypatch.setenv("AWS_GPU_AMI_ID", "ami-12345")
    monkeypatch.setenv("AWS_SUBNET_ID", "subnet-abc")
    monkeypatch.setenv("AWS_SECURITY_GROUP_ID", "sg-abc")

    from backend.services.gpu_provider.aws import AwsGpuProvider

    mock_ec2 = MagicMock()
    mock_ec2.describe_instances.return_value = {"Reservations": []}
    mock_ec2.run_instances.return_value = {
        "Instances": [
            {
                "InstanceId": "i-0123456789abcdef0",
                "InstanceType": "g5.xlarge",
                "State": {"Name": "pending"},
                "Placement": {"AvailabilityZone": "us-east-1a"},
                "ImageId": "ami-12345",
            }
        ]
    }
    mock_ec2.describe_instance_status.return_value = {
        "InstanceStatuses": [
            {
                "SystemStatus": {"Status": "ok"},
                "InstanceStatus": {"Status": "ok"},
            }
        ]
    }

    provider = AwsGpuProvider()
    with patch.object(provider, "_ec2_client", return_value=mock_ec2):
        instance = provider.create_gpu_instance()

    assert instance.instance_id == "i-0123456789abcdef0"
    assert instance.provider == "aws"
    mock_ec2.run_instances.assert_called_once()
    run_kwargs = mock_ec2.run_instances.call_args.kwargs
    assert run_kwargs["ImageId"] == "ami-12345"
    assert run_kwargs["InstanceType"] == "g5.xlarge"
    assert "UserData" in run_kwargs
    assert "nvidia-container-toolkit" in run_kwargs["UserData"]


def test_aws_provider_reuses_existing_instance(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "aws")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret")
    monkeypatch.setenv("AWS_GPU_AMI_ID", "ami-12345")
    monkeypatch.setenv("AWS_SUBNET_ID", "subnet-abc")
    monkeypatch.setenv("AWS_SECURITY_GROUP_ID", "sg-abc")

    from backend.services.gpu_provider.aws import AwsGpuProvider

    existing = {
        "InstanceId": "i-existing",
        "InstanceType": "g5.xlarge",
        "State": {"Name": "running"},
        "PublicIpAddress": "203.0.113.10",
        "Placement": {"AvailabilityZone": "us-east-1a"},
        "ImageId": "ami-12345",
    }

    mock_ec2 = MagicMock()
    mock_ec2.describe_instances.return_value = {"Reservations": [{"Instances": [existing]}]}

    provider = AwsGpuProvider()
    with patch.object(provider, "_ec2_client", return_value=mock_ec2):
        instance = provider.create_gpu_instance()

    assert instance.instance_id == "i-existing"
    assert instance.state == GpuInstanceState.READY
    mock_ec2.run_instances.assert_not_called()


def test_aws_provider_submit_and_terminate(monkeypatch):
    monkeypatch.setenv("GPU_PROVIDER", "aws")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret")

    from backend.services.gpu_provider.aws import AwsGpuProvider

    mock_ec2 = MagicMock()
    provider = AwsGpuProvider()
    instance = GpuInstance(
        instance_id="i-terminate-me",
        provider="aws",
        region="us-east-1",
        size="g5.xlarge",
        state=GpuInstanceState.RUNNING,
    )

    dispatched: list[str] = []
    monkeypatch.setattr(
        "backend.workers.gpu_training_tasks.run_gpu_training_job.delay",
        lambda job_id: dispatched.append(job_id),
    )

    with patch.object(provider, "_ec2_client", return_value=mock_ec2):
        provider.submit_training_job("job-1", instance)
        provider.terminate_instance("i-terminate-me")

    assert dispatched == ["job-1"]
    mock_ec2.terminate_instances.assert_called_once_with(InstanceIds=["i-terminate-me"])


def test_aws_get_instance_status_ready(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret")

    from backend.services.gpu_provider.aws import AwsGpuProvider

    mock_ec2 = MagicMock()
    mock_ec2.describe_instances.return_value = {
        "Reservations": [
            {
                "Instances": [
                    {
                        "InstanceId": "i-ready",
                        "State": {"Name": "running"},
                        "PublicIpAddress": "203.0.113.10",
                    }
                ]
            }
        ]
    }
    mock_ec2.describe_instance_status.return_value = {
        "InstanceStatuses": [
            {
                "SystemStatus": {"Status": "ok"},
                "InstanceStatus": {"Status": "ok"},
            }
        ]
    }

    provider = AwsGpuProvider()
    with patch.object(provider, "_ec2_client", return_value=mock_ec2):
        status = provider.get_instance_status("i-ready")

    assert status.state == GpuInstanceState.READY
    assert status.public_ip == "203.0.113.10"
