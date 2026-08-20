"""Model registry tests."""

from __future__ import annotations

from sqlalchemy import select

from backend.models.model_registry import ModelRegistry, ModelRegistryStatus
from backend.models.training_job import TrainingJob, TrainingJobStatus
from backend.services.model_registry_service import ModelRegistryService


def test_successful_model_registration(db_session):
    job = TrainingJob(
        job_id="training_job_registry",
        dataset_count=10,
        dataset_version="reg-v1",
        status=TrainingJobStatus.COMPLETED,
        model_version="1.0.0",
        accuracy_score=91.0,
        output_model_path="/models/kaithi-hindi-llama-v1",
        evaluation_report_path="/models/kaithi-hindi-llama-v1/evaluation_report.json",
    )
    db_session.add(job)
    db_session.commit()

    service = ModelRegistryService()
    entry = service.register_from_job(
        db_session,
        job,
        model_name="Kaithi-Hindi-Llama",
        promote_to_production=True,
    )

    assert entry.model_name == "Kaithi-Hindi-Llama"
    assert entry.version == "1.0.0"
    assert entry.accuracy == 91.0
    assert entry.status == ModelRegistryStatus.PRODUCTION

    production = service.get_production_model(db_session, "Kaithi-Hindi-Llama")
    assert production is not None
    assert production.id == entry.id


def test_archives_previous_production_model(db_session):
    service = ModelRegistryService()
    service.register_model(
        db_session,
        model_name="Kaithi-Hindi-Llama",
        version="0.9.0",
        path="/models/v0",
        accuracy=88.0,
        training_job_id="old-job",
        promote_to_production=True,
    )

    service.register_model(
        db_session,
        model_name="Kaithi-Hindi-Llama",
        version="1.0.0",
        path="/models/v1",
        accuracy=91.0,
        training_job_id="new-job",
        promote_to_production=True,
    )

    models = list(
        db_session.scalars(
            select(ModelRegistry).where(ModelRegistry.model_name == "Kaithi-Hindi-Llama")
        )
    )
    statuses = {model.version: model.status for model in models}
    assert statuses["1.0.0"] == ModelRegistryStatus.PRODUCTION
    assert statuses["0.9.0"] == ModelRegistryStatus.ARCHIVED
