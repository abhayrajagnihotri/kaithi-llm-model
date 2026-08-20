"""DigitalOcean GPU droplet provider."""

from __future__ import annotations

import json
import logging
import textwrap

import httpx

from backend.config.settings import get_settings
from backend.services.gpu.base_provider import (
    BaseGpuProvider,
    GpuDetails,
    GpuInstanceInfo,
    GpuInstanceState,
    GpuInstanceStatus,
    ProviderCredentials,
)
from backend.gpu.services.digitalocean_api import is_missing_tag_permission
from backend.services.gpu.ssh_utils import execute_ssh_command, parse_nvidia_smi

logger = logging.getLogger(__name__)

_DO_API = "https://api.digitalocean.com/v2"
_STATE_MAP = {
    "new": GpuInstanceState.PROVISIONING,
    "active": GpuInstanceState.RUNNING,
    "off": GpuInstanceState.STOPPING,
    "archive": GpuInstanceState.TERMINATED,
}


class DigitalOceanGpuProvider(BaseGpuProvider):
    provider_name = "digitalocean"

    def __init__(self, credentials: ProviderCredentials | None = None) -> None:
        settings = get_settings()
        creds = credentials or ProviderCredentials(
            provider_name="digitalocean",
            api_token=settings.do_token,
            region=settings.do_region,
            extra={
                "ssh_key_id": settings.do_ssh_key_id,
                "image": settings.do_gpu_image or "ubuntu-22-04-x64",
                "ssh_username": settings.do_ssh_username or "root",
                "ssh_private_key": settings.do_ssh_private_key,
            },
        )
        self._creds = creds
        self._poll_seconds = settings.gpu_instance_ready_timeout_seconds

    def _headers(self) -> dict[str, str]:
        if not self._creds.api_token:
            raise RuntimeError("DigitalOcean API token is required.")
        return {
            "Authorization": f"Bearer {self._creds.api_token}",
            "Content-Type": "application/json",
        }

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict | None = None,
        params: dict | None = None,
    ) -> dict:
        url = f"{_DO_API}{path}"
        with httpx.Client(timeout=60.0) as client:
            response = client.request(
                method, url, headers=self._headers(), json=json_body, params=params
            )
        if response.status_code >= 400:
            raise RuntimeError(
                f"DigitalOcean API error ({response.status_code}): {response.text[:500]}"
            )
        return response.json() if response.content else {}

    def create_instance(
        self,
        *,
        instance_type: str,
        region: str,
        gpu_name: str,
        job_id: str,
    ) -> GpuInstanceInfo:
        ssh_key_id = self._creds.extra.get("ssh_key_id", "")
        if not ssh_key_id:
            raise RuntimeError("DO_SSH_KEY_ID is required to provision a GPU droplet.")

        droplet_name = f"kaithi-gpu-{job_id}"
        user_data = self._build_cloud_init()
        payload = {
            "name": droplet_name,
            "region": region or self._creds.region or "nyc3",
            "size": instance_type,
            "image": self._creds.extra.get("image", "ubuntu-22-04-x64"),
            "ssh_keys": [int(ssh_key_id)] if ssh_key_id.isdigit() else [ssh_key_id],
            "user_data": user_data,
        }
        tagged_payload = {
            **payload,
            "tags": ["kaithi-gpu-worker", "kaithi-training", f"job-{job_id}"],
        }

        try:
            data = self._request("POST", "/droplets", json_body=tagged_payload)
        except RuntimeError as exc:
            if not is_missing_tag_permission(str(exc)):
                raise
            logger.warning(
                "DigitalOcean token lacks tag:create; creating training droplet without tags name=%s",
                droplet_name,
            )
            data = self._request("POST", "/droplets", json_body=payload)
        droplet = data.get("droplet")
        if not droplet:
            raise RuntimeError("DigitalOcean droplet creation returned no droplet.")

        return self._droplet_to_info(droplet, gpu_name=gpu_name, job_id=job_id)

    def _droplet_to_info(
        self, droplet: dict, *, gpu_name: str = "", job_id: str = ""
    ) -> GpuInstanceInfo:
        status = droplet.get("status", "new")
        state = _STATE_MAP.get(status, GpuInstanceState.PROVISIONING)
        public_ip = None
        private_ip = None
        for net in droplet.get("networks", {}).get("v4", []):
            if net.get("type") == "public":
                public_ip = net.get("ip_address")
            elif net.get("type") == "private":
                private_ip = net.get("ip_address")

        if status == "active" and public_ip:
            state = GpuInstanceState.READY

        return GpuInstanceInfo(
            instance_id=str(droplet["id"]),
            provider=self.provider_name,
            region=droplet.get("region", {}).get("slug", self._creds.region or ""),
            instance_type=droplet.get("size_slug", ""),
            public_ip=public_ip,
            private_ip=private_ip,
            state=state,
            metadata={"gpu_name": gpu_name, "job_id": job_id, "droplet_name": droplet.get("name", "")},
        )

    def _build_cloud_init(self) -> str:
        settings = get_settings()
        worker_image = settings.gpu_worker_docker_image or "kaithi-training-worker:latest"
        return textwrap.dedent(
            f"""\
            #cloud-config
            package_update: true
            packages:
              - docker.io
              - git
              - curl
            runcmd:
              - curl -fsSL https://get.docker.com | sh
              - systemctl enable docker
              - systemctl start docker
              - docker pull {worker_image} || true
              - |
                docker run -d --restart unless-stopped --gpus all \\
                  --name kaithi-training-worker \\
                  -p 8080:8080 \\
                  -e TRAINING_SIMULATION=false \\
                  -e GPU_PROVIDER=digitalocean \\
                  {worker_image}
              - touch /var/log/kaithi-gpu-worker-ready
            """
        )

    def configure_instance(self, instance: GpuInstanceInfo) -> GpuDetails:
        return self.get_gpu_details(instance)

    def get_gpu_details(self, instance: GpuInstanceInfo) -> GpuDetails:
        try:
            output = self.execute_command(
                instance,
                "nvidia-smi --query-gpu=name,memory.total,driver_version,cuda_version --format=csv,noheader",
                timeout=60,
            )
            parsed = parse_nvidia_smi(output)
            return GpuDetails(
                gpu_model=str(parsed.get("gpu_model", instance.metadata.get("gpu_name", "unknown"))),
                vram_gb=parsed.get("vram_gb"),  # type: ignore[arg-type]
                cuda_version=str(parsed.get("cuda_version", "")) or None,
                driver_version=str(parsed.get("driver_version", "")) or None,
                raw_output=output,
            )
        except Exception as exc:
            logger.warning("Could not fetch DO GPU details: %s", exc)
            return GpuDetails(gpu_model=instance.metadata.get("gpu_name", "unknown"))

    def execute_command(self, instance: GpuInstanceInfo, command: str, *, timeout: int = 300) -> str:
        if not instance.public_ip:
            raise RuntimeError("Droplet has no public IP for SSH.")
        return execute_ssh_command(
            host=instance.public_ip,
            username=self._creds.extra.get("ssh_username", "root"),
            command=command,
            private_key=self._creds.extra.get("ssh_private_key"),
            timeout=timeout,
        )

    def deploy_training_worker(
        self,
        instance: GpuInstanceInfo,
        *,
        env: dict[str, str],
        worker_image: str,
    ) -> None:
        self.wait_until_ready(instance, timeout_seconds=self._poll_seconds)

    def get_instance_status(self, instance_id: str) -> GpuInstanceStatus:
        data = self._request("GET", f"/droplets/{instance_id}")
        droplet = data.get("droplet", {})
        info = self._droplet_to_info(droplet)
        state = info.state
        if state == GpuInstanceState.RUNNING and info.public_ip:
            state = GpuInstanceState.READY
        return GpuInstanceStatus(
            instance_id=instance_id,
            state=state,
            message=json.dumps({"status": droplet.get("status"), "ip": info.public_ip}),
            public_ip=info.public_ip,
        )

    def terminate_instance(self, instance_id: str) -> None:
        self._request("DELETE", f"/droplets/{instance_id}")
        logger.info("Terminated DigitalOcean GPU droplet %s", instance_id)
