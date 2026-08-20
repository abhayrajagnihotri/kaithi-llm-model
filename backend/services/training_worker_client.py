"""HTTP client for remote GPU training worker."""

from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

DEFAULT_WORKER_PORT = 8080
DEFAULT_TIMEOUT = 30.0


class TrainingWorkerClient:
    """Communicate with kaithi-training-worker on a GPU instance."""

    def __init__(self, base_url: str, *, timeout: float = DEFAULT_TIMEOUT) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    @classmethod
    def from_ip(cls, ip_address: str, *, port: int = DEFAULT_WORKER_PORT) -> "TrainingWorkerClient":
        return cls(f"http://{ip_address}:{port}")

    def health(self) -> dict[str, Any]:
        return self._get("/health")

    def start_training(
        self,
        *,
        job_id: str,
        model: str,
        dataset: dict[str, Any],
        training_config: dict[str, Any],
        worker_env: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "job_id": job_id,
            "model": model,
            "dataset": dataset,
            "training_config": training_config,
        }
        if worker_env:
            payload["worker_env"] = worker_env
        return self._post("/training/start", payload)

    def get_status(self, job_id: str) -> dict[str, Any]:
        return self._get(f"/training/status/{job_id}")

    def get_logs(self, job_id: str) -> dict[str, Any]:
        return self._get(f"/training/logs/{job_id}")

    def stop_training(self, job_id: str) -> dict[str, Any]:
        return self._post("/training/stop", {"job_id": job_id})

    def _get(self, path: str) -> dict[str, Any]:
        with httpx.Client(timeout=self._timeout) as client:
            response = client.get(f"{self._base_url}{path}")
        response.raise_for_status()
        return response.json()

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        with httpx.Client(timeout=self._timeout) as client:
            response = client.post(f"{self._base_url}{path}", json=payload)
        response.raise_for_status()
        return response.json()
