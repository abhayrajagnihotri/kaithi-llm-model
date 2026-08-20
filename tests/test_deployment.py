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
    assert "frontend:" in content
    assert "nginx:" not in content


def test_caddyfile_exists():
    caddy = ROOT / "backend" / "deployment" / "Caddyfile"
    assert caddy.is_file()
    content = caddy.read_text(encoding="utf-8")
    assert "kaithi-ai.eduyogi.co" in content
    assert "reverse_proxy" in content
    assert "127.0.0.1:3000" in content
    assert "127.0.0.1:8000" in content


def test_nginx_config_exists():
    """Legacy reference config — production uses host Caddy instead."""
    nginx = ROOT / "backend" / "deployment" / "nginx.conf"
    assert nginx.is_file()
    assert "proxy_pass" in nginx.read_text(encoding="utf-8")


def test_deployment_docs_exist():
    docs = ROOT / "backend" / "deployment" / "DEPLOYMENT.md"
    assert docs.is_file()
    assert "Caddy" in docs.read_text(encoding="utf-8")


def test_ci_pipeline_exists():
    pipeline = ROOT / ".github" / "workflows" / "pipeline.yml"
    assert pipeline.is_file()


def test_prometheus_config_exists():
    prom = ROOT / "monitoring" / "prometheus.yml"
    assert prom.is_file()
