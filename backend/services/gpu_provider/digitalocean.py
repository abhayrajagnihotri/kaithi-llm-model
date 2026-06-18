"""DigitalOcean GPU droplet provider."""

from __future__ import annotations

import json
import logging
import textwrap
import time
from typing import Any

import httpx

from backend.config.settings import get_settings
from backend.services.gpu_provider.base import (
    GpuInstance,
    GpuInstanceState,
    GpuInstanceStatus,
    GpuProvider,
)

logger = logging.getLogger(__name__)

_DO_API = "https://api.digitalocean.com/v2"
_STATE_MAP = {
    "new": GpuInstanceState.PROVISIONING,
    "active": GpuInstanceState.RUNNING,
    "off": GpuInstanceState.STOPPING,
    "archive": GpuInstanceState.TERMINATED,
}


class DigitalOceanGpuProvider(GpuProvider):
    """Provision DigitalOcean GPU droplets and dispatch jobs via shared Celery."""

    provider_name = "digitalocean"

    def __init__(self) -> None:
        settings = get_settings()
        self._token = settings.do_token
        self._region = settings.do_region
        self._size = settings.do_gpu_size
        self._ssh_key_id = settings.do_ssh_key_id
        self._image = settings.do_gpu_image or "ubuntu-22-04-x64"
        self._droplet_name = settings.do_gpu_droplet_name
        self._poll_seconds = settings.gpu_instance_ready_timeout_seconds
        self._active_instance: GpuInstance | None = None

    def _headers(self) -> dict[str, str]:
        if not self._token:
            raise RuntimeError("DO_TOKEN is required when GPU_PROVIDER=digitalocean.")
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{_DO_API}{path}"
        with httpx.Client(timeout=60.0) as client:
            response = client.request(
                method,
                url,
                headers=self._headers(),
                json=json_body,
                params=params,
            )
        if response.status_code >= 400:
            raise RuntimeError(
                f"DigitalOcean API error ({response.status_code}): {response.text[:500]}"
            )
        if response.content:
            return response.json()
        return {}

    def _find_existing_droplet(self) -> dict[str, Any] | None:
        data = self._request("GET", "/droplets", params={"tag_name": "kaithi-gpu-worker"})
        for droplet in data.get("droplets", []):
            if droplet.get("name") == self._droplet_name:
                return droplet
        return None

    def _droplet_to_instance(self, droplet: dict[str, Any]) -> GpuInstance:
        status = droplet.get("status", "new")
        state = _STATE_MAP.get(status, GpuInstanceState.PROVISIONING)
        public_ip = None
        private_ip = None
        for net in droplet.get("networks", {}).get("v4", []):
            if net.get("type") == "public":
                public_ip = net.get("ip_address")
            elif net.get("type") == "private":
                private_ip = net.get("ip_address")

        return GpuInstance(
            instance_id=str(droplet["id"]),
            provider=self.provider_name,
            region=droplet.get("region", {}).get("slug", self._region),
            size=droplet.get("size_slug", self._size),
            public_ip=public_ip,
            private_ip=private_ip,
            state=state if status == "active" and public_ip else GpuInstanceState.PROVISIONING,
            metadata={"droplet_name": droplet.get("name", "")},
        )

    def create_gpu_instance(self) -> GpuInstance:
        existing = self._find_existing_droplet()
        if existing:
            instance = self._droplet_to_instance(existing)
            self._active_instance = instance
            logger.info("Reusing DigitalOcean GPU droplet %s", instance.instance_id)
            return instance

        if not self._ssh_key_id:
            raise RuntimeError("DO_SSH_KEY_ID is required to provision a GPU droplet.")

        user_data = self._build_cloud_init()
        payload: dict[str, Any] = {
            "name": self._droplet_name,
            "region": self._region,
            "size": self._size,
            "image": self._image,
            "ssh_keys": [int(self._ssh_key_id)] if self._ssh_key_id.isdigit() else [self._ssh_key_id],
            "tags": ["kaithi-gpu-worker", "kaithi-training"],
            "user_data": user_data,
        }

        data = self._request("POST", "/droplets", json_body=payload)
        droplet = data.get("droplet")
        if not droplet:
            raise RuntimeError("DigitalOcean droplet creation returned no droplet.")

        instance = self._droplet_to_instance(droplet)
        self._active_instance = instance
        logger.info("Created DigitalOcean GPU droplet %s", instance.instance_id)
        return instance

    def configure_environment(self, *, job_db_id: str) -> dict[str, str]:
        settings = get_settings()
        env = {
            "TRAINING_JOB_ID": job_db_id,
            "TRAINING_SIMULATION": "false",
            "GPU_PROVIDER": "digitalocean",
            "DATABASE_URL": settings.database_url,
            "REDIS_URL": settings.redis_url,
            "CELERY_BROKER_URL": settings.broker_url,
            "CELERY_RESULT_BACKEND": settings.result_backend,
            "STORAGE_BACKEND": settings.resolved_storage_backend,
            "STORAGE_PROVIDER": settings.resolved_storage_provider,
        }

        if settings.resolved_s3_access_key:
            env["S3_ACCESS_KEY"] = settings.resolved_s3_access_key
            env["S3_SECRET_KEY"] = settings.resolved_s3_secret_key
            env["S3_BUCKET"] = settings.resolved_s3_bucket
            env["S3_REGION"] = settings.resolved_s3_region
            env["S3_ENDPOINT"] = settings.resolved_s3_endpoint

        return env

    def _build_cloud_init(self) -> str:
        """Cloud-init script to bootstrap NVIDIA Docker and the training worker."""
        settings = get_settings()
        worker_image = settings.gpu_worker_docker_image or "kaithi-gpu-worker:latest"
        script = textwrap.dedent(
            f"""\
            #cloud-config
            package_update: true
            packages:
              - docker.io
              - git
            runcmd:
              - curl -fsSL https://get.docker.com | sh
              - systemctl enable docker
              - systemctl start docker
              - |
                if command -v nvidia-smi >/dev/null 2>&1; then
                  echo "NVIDIA driver detected"
                else
                  echo "Install NVIDIA drivers on the GPU image before training"
                fi
              - docker pull {worker_image} || true
              - |
                docker run -d --restart unless-stopped --gpus all \\
                  --name kaithi-gpu-worker \\
                  -e TRAINING_SIMULATION=false \\
                  -e GPU_PROVIDER=digitalocean \\
                  {worker_image} \\
                  celery -A backend.workers.celery_app.celery_app worker --loglevel=info
            """
        )
        return script

    def deploy_training_worker(self, instance: GpuInstance, env: dict[str, str]) -> None:
        """Worker is deployed via cloud-init on droplet creation."""
        deadline = time.time() + self._poll_seconds
        while time.time() < deadline:
            status = self.get_instance_status(instance.instance_id)
            if status.state in {GpuInstanceState.RUNNING, GpuInstanceState.READY}:
                logger.info(
                    "DigitalOcean GPU droplet %s is ready at %s",
                    instance.instance_id,
                    status.public_ip,
                )
                return
            time.sleep(10)

        raise RuntimeError(
            f"DigitalOcean droplet {instance.instance_id} did not become ready "
            f"within {self._poll_seconds}s."
        )

    def submit_training_job(self, job_db_id: str, instance: GpuInstance) -> None:
        from backend.workers.gpu_training_tasks import run_gpu_training_job

        run_gpu_training_job.delay(job_db_id)
        logger.info(
            "Submitted training job %s to Celery (DO droplet %s @ %s)",
            job_db_id,
            instance.instance_id,
            instance.public_ip,
        )

    def get_instance_status(self, instance_id: str) -> GpuInstanceStatus:
        data = self._request("GET", f"/droplets/{instance_id}")
        droplet = data.get("droplet", {})
        instance = self._droplet_to_instance(droplet)
        state = instance.state
        if state == GpuInstanceState.RUNNING and instance.public_ip:
            state = GpuInstanceState.READY
        return GpuInstanceStatus(
            instance_id=instance_id,
            state=state,
            message=json.dumps({"status": droplet.get("status"), "ip": instance.public_ip}),
            public_ip=instance.public_ip,
        )

    def terminate_instance(self, instance_id: str) -> None:
        self._request("DELETE", f"/droplets/{instance_id}")
        if self._active_instance and self._active_instance.instance_id == instance_id:
            self._active_instance = None
        logger.info("Terminated DigitalOcean GPU droplet %s", instance_id)
