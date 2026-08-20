"""Tests for multi-cloud GPU orchestration."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from backend.models.gpu_catalog import GpuCatalog
from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.cloud_provider_service import CloudProviderService
from backend.services.gpu.factory import get_provider_class
from backend.services.gpu.local_provider import LocalGpuProvider
from backend.services.training_orchestrator import TrainingOrchestratorService


@pytest.fixture
def sample_training_job(db_session):
    job = TrainingJob(
        job_id="training_job_001",
        dataset_count=100,
        dataset_version="v1.0.0",
        status=TrainingJobStatus.CREATED,
        model_name="kaithi-llm-v1",
        progress=0.0,
    )
    db_session.add(job)
    db_session.commit()
    db_session.refresh(job)
    return job


def test_provider_factory_includes_runpod():
    assert get_provider_class("runpod").provider_name == "runpod"


def test_local_provider_creates_instance():
    provider = LocalGpuProvider()
    instance = provider.create_instance(
        instance_type="local",
        region="local",
        gpu_name="Local GPU",
        job_id="job-001",
    )
    assert instance.provider == "local"
    assert instance.state.value == "ready"


def test_cloud_provider_service_seeds_catalog(db_session):
    service = CloudProviderService()
    providers = service.ensure_providers(db_session)
    names = {p.provider_name for p in providers}
    assert "aws" in names
    assert "runpod" in names
    assert "digitalocean" in names
    assert "local" in names

    catalog = service.list_gpu_catalog(db_session, provider_name="runpod")
    assert len(catalog) >= 1
    assert catalog[0]["provider_name"] == "runpod"


def test_estimate_training_cost(db_session):
    service = CloudProviderService()
    service.ensure_providers(db_session)
    catalog = service.list_gpu_catalog(db_session, provider_name="runpod")
    entry = db_session.get(GpuCatalog, catalog[0]["id"])
    assert entry is not None
    cost = service.estimate_training_cost(entry, epochs=3)
    assert cost > 0


def test_orchestrator_local_runs_pipeline(db_session, sample_training_job):
    job = sample_training_job
    job.provider = "local"
    db_session.commit()

    with patch.object(
        TrainingOrchestratorService,
        "_run_local",
        return_value={"success": True, "job_id": job.id},
    ) as mock_run:
        result = TrainingOrchestratorService().run(db_session, job.id)

    assert result["success"] is True
    mock_run.assert_called_once()


def test_orchestrator_cloud_provisions_gpu(db_session, sample_training_job):
    service = CloudProviderService()
    providers = service.ensure_providers(db_session)
    aws = next(p for p in providers if p.provider_name == "aws")
    catalog = service.list_gpu_catalog(db_session, provider_name="aws")
    gpu_entry = catalog[0]

    job = sample_training_job
    job.cloud_provider_id = aws.id
    job.gpu_catalog_id = gpu_entry["id"]
    job.provider = "aws"
    db_session.commit()

    mock_instance = MagicMock()
    mock_instance.instance_id = "i-test123"
    mock_instance.public_ip = "203.0.113.10"
    mock_instance.state.value = "ready"
    mock_instance.metadata = {}

    from backend.services.gpu.base_provider import GpuInstanceState

    mock_status = MagicMock()
    mock_status.state = GpuInstanceState.READY
    mock_status.public_ip = "203.0.113.10"

    mock_provider = MagicMock()
    mock_provider.create_instance.return_value = mock_instance
    mock_provider.configure_instance.return_value = MagicMock(
        gpu_model="A10G", vram_gb=24.0, cuda_version="12.1", driver_version="535"
    )
    mock_provider.get_instance_status.return_value = mock_status

    mock_client = MagicMock()
    mock_client.start_training.return_value = {"success": True}
    mock_client.get_status.return_value = {
        "status": "COMPLETED",
        "progress": 100.0,
        "epoch": 3,
        "total_epochs": 3,
    }
    mock_client.get_logs.return_value = {"logs": "done"}

    with (
        patch("backend.services.training_orchestrator.create_provider", return_value=mock_provider),
        patch(
            "backend.services.training_orchestrator.TrainingWorkerClient.from_ip",
            return_value=mock_client,
        ),
    ):
        result = TrainingOrchestratorService().run(db_session, job.id)

    assert result["success"] is True
    mock_provider.create_instance.assert_called_once()
    mock_provider.terminate_instance.assert_called_once_with("i-test123")


def test_training_worker_health():
    from fastapi.testclient import TestClient

    from backend.training_worker.app import app

    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
