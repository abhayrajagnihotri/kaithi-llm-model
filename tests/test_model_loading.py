"""Model server loading tests."""

from __future__ import annotations

import pytest

from backend.services.model_server import ModelServer, reset_model_server


@pytest.fixture(autouse=True)
def _clean():
    reset_model_server()
    yield
    reset_model_server()


def test_load_and_predict(monkeypatch):
    monkeypatch.setenv("INFERENCE_SIMULATION", "true")
    from backend.config.settings import get_settings

    get_settings.cache_clear()

    server = ModelServer.get_instance()
    server.load_model(model_name="kaithi-hindi-llama", version="1.0.0")
    output = server.predict("sample kaithi")
    assert "kaithi-hindi-llama" in output
    assert server.is_ready


def test_reload_model(monkeypatch):
    monkeypatch.setenv("INFERENCE_SIMULATION", "true")
    from backend.config.settings import get_settings

    get_settings.cache_clear()

    server = ModelServer.get_instance()
    server.load_model(version="1.0.0")
    assert server.reload_model(version="1.0.1")
    info = server.get_version_info()
    assert info.version == "1.0.1"


def test_rollback_model(db_session, monkeypatch):
    monkeypatch.setenv("INFERENCE_SIMULATION", "true")
    from backend.config.settings import get_settings
    from backend.models.model_registry import ModelRegistry, ModelRegistryStatus
    from backend.services.model_service import ModelService

    get_settings.cache_clear()

    current = ModelRegistry(
        model_name="kaithi-hindi-llama",
        version="2.0.0",
        path="/models/v2",
        accuracy=91.0,
        status=ModelRegistryStatus.PRODUCTION,
    )
    archived = ModelRegistry(
        model_name="kaithi-hindi-llama",
        version="1.0.0",
        path="/models/v1",
        accuracy=85.0,
        status=ModelRegistryStatus.ARCHIVED,
    )
    db_session.add_all([current, archived])
    db_session.commit()

    service = ModelService()
    service._server.load_model(version="2.0.0", accuracy=91.0)

    rolled_back = service.rollback_model(db_session)
    assert rolled_back.version == "1.0.0"
    assert rolled_back.status == ModelRegistryStatus.DEPLOYED
    assert service._server.get_version_info().version == "1.0.0"
