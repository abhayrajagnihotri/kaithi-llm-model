"""Deployment configuration smoke tests."""

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_production_compose_exists():
    compose = ROOT / "backend" / "deployment" / "docker-compose.prod.yml"
    assert compose.is_file()
    content = compose.read_text(encoding="utf-8")
    assert "backend:" in content
    assert "celery-worker:" in content
    assert "nginx:" in content


def test_nginx_config_exists():
    nginx = ROOT / "backend" / "deployment" / "nginx.conf"
    assert nginx.is_file()
    assert "proxy_pass" in nginx.read_text(encoding="utf-8")


def test_ci_pipeline_exists():
    pipeline = ROOT / ".github" / "workflows" / "pipeline.yml"
    assert pipeline.is_file()


def test_prometheus_config_exists():
    prom = ROOT / "monitoring" / "prometheus.yml"
    assert prom.is_file()
