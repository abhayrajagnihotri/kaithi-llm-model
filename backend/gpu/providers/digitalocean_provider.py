"""DigitalOcean GPU droplet provider driver."""

from __future__ import annotations

import logging

import httpx

from backend.gpu.domain import (
    GpuHardware,
    GpuMetrics,
    GpuProviderError,
    ProviderInstance,
    ProviderState,
    SpawnRequest,
)
from backend.gpu.providers.base import GpuProvider
from backend.gpu.services import provisioning_service as prov

logger = logging.getLogger(__name__)

_DO_API = "https://api.digitalocean.com/v2"
_STATE_MAP: dict[str, ProviderState] = {
    "new": ProviderState.PROVISIONING,
    "active": ProviderState.RUNNING,
    "off": ProviderState.STOPPED,
    "archive": ProviderState.TERMINATED,
}


class DigitalOceanGpuProvider(GpuProvider):
    provider_name = "digitalocean"

    def _headers(self) -> dict[str, str]:
        self.creds.require("api_token")
        return {
            "Authorization": f"Bearer {self.creds.api_token}",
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
        try:
            with httpx.Client(timeout=60.0) as client:
                response = client.request(
                    method,
                    url,
                    headers=self._headers(),
                    json=json_body,
                    params=params,
                )
        except httpx.HTTPError as exc:
            raise GpuProviderError(f"DigitalOcean request failed: {exc}") from exc
        if response.status_code >= 400:
            raise GpuProviderError(
                f"DigitalOcean API error ({response.status_code}): {response.text[:400]}"
            )
        return response.json() if response.content else {}

    def _action(self, instance_id: str, action_type: str) -> None:
        self._request(
            "POST", f"/droplets/{instance_id}/actions", json_body={"type": action_type}
        )

    # --- Validation --------------------------------------------------------

    def validate_connection(self) -> dict:
        """Confirm the API token via GET /v2/account."""
        self.creds.require("api_token")
        try:
            account = self._request("GET", "/account").get("account", {})
        except GpuProviderError as exc:
            return {"ok": False, "message": str(exc), "details": {}}
        return {
            "ok": True,
            "message": "DigitalOcean token valid.",
            "details": {
                "email": account.get("email"),
                "status": account.get("status"),
                "droplet_limit": account.get("droplet_limit"),
            },
        }

    # --- Lifecycle ---------------------------------------------------------

    def create_instance(self, request: SpawnRequest) -> ProviderInstance:
        extra = self.creds.extra
        ssh_key_id = extra.get("ssh_key_id", "")
        if not ssh_key_id:
            raise GpuProviderError("DO_SSH_KEY_ID (extra.ssh_key_id) is required.")

        worker_image = extra.get("worker_image", "kaithi-training-worker:latest")
        payload = {
            "name": request.name or f"kaithi-gpu-{request.ref}",
            "region": request.region or self.creds.region or "nyc3",
            "size": request.instance_type,
            "image": extra.get("image", "ubuntu-22-04-x64"),
            "ssh_keys": [int(ssh_key_id)] if ssh_key_id.isdigit() else [ssh_key_id],
            "tags": ["kaithi-gpu-worker", f"purpose-{request.purpose.value.lower()}"],
            "user_data": prov.build_user_data(
                provider=self.provider_name,
                worker_image=worker_image,
                extra_env=prov.worker_bootstrap_env(
                    purpose=request.purpose.value,
                    provider=self.provider_name,
                ),
                use_cloud_config=True,
            ),
        }
        droplet = self._request("POST", "/droplets", json_body=payload).get("droplet")
        if not droplet:
            raise GpuProviderError("DigitalOcean droplet creation returned no droplet.")
        return self._to_instance(droplet, gpu_name=request.gpu_name)

    def list_instances(self, *, tag: str = "kaithi-gpu-worker") -> list[ProviderInstance]:
        instances: list[ProviderInstance] = []
        page = 1
        while True:
            payload = self._request(
                "GET",
                "/droplets",
                params={"tag_name": tag, "per_page": 200, "page": page},
            )
            droplets = payload.get("droplets") or []
            for droplet in droplets:
                instances.append(self._to_instance(droplet))
            links = payload.get("links") or {}
            if not links.get("pages", {}).get("next"):
                break
            page += 1
        return instances

    def start_instance(self, instance_id: str) -> None:
        self._action(instance_id, "power_on")
        logger.info("Powered on DO droplet %s", instance_id)

    def stop_instance(self, instance_id: str) -> None:
        self._action(instance_id, "power_off")
        logger.info("Powered off DO droplet %s", instance_id)

    def restart_instance(self, instance_id: str) -> None:
        self._action(instance_id, "reboot")
        logger.info("Rebooted DO droplet %s", instance_id)

    def terminate_instance(self, instance_id: str) -> None:
        self._request("DELETE", f"/droplets/{instance_id}")
        logger.info("Destroyed DO droplet %s", instance_id)

    def get_status(self, instance_id: str) -> ProviderInstance:
        droplet = self._request("GET", f"/droplets/{instance_id}").get("droplet", {})
        if not droplet:
            return ProviderInstance(
                instance_id=instance_id,
                provider=self.provider_name,
                region=self.creds.region or "",
                instance_type="",
                state=ProviderState.TERMINATED,
            )
        return self._to_instance(droplet)

    def _to_instance(self, droplet: dict, *, gpu_name: str = "") -> ProviderInstance:
        status = droplet.get("status", "new")
        state = _STATE_MAP.get(status, ProviderState.PROVISIONING)
        public_ip = private_ip = None
        for net in droplet.get("networks", {}).get("v4", []):
            if net.get("type") == "public":
                public_ip = net.get("ip_address")
            elif net.get("type") == "private":
                private_ip = net.get("ip_address")
        if status == "active" and public_ip:
            state = ProviderState.READY
        return ProviderInstance(
            instance_id=str(droplet["id"]),
            provider=self.provider_name,
            region=droplet.get("region", {}).get("slug", self.creds.region or ""),
            instance_type=droplet.get("size_slug", ""),
            state=state,
            public_ip=public_ip,
            private_ip=private_ip,
            raw={"gpu_name": gpu_name, "do_status": status},
        )

    # --- Telemetry ---------------------------------------------------------

    def get_metrics(self, instance: ProviderInstance) -> GpuMetrics:
        if not instance.public_ip:
            return GpuMetrics(available=False, message="Droplet has no public IP yet.")
        try:
            return prov.parse_metrics(self._ssh(instance, prov.metrics_command()))
        except GpuProviderError as exc:
            return GpuMetrics(available=False, message=str(exc))

    def get_hardware(self, instance: ProviderInstance) -> GpuHardware:
        if not instance.public_ip:
            return GpuHardware(gpu_model=str(instance.raw.get("gpu_name", "unknown")))
        try:
            return prov.parse_hardware(
                self._ssh(instance, prov.hardware_command()),
                fallback_model=str(instance.raw.get("gpu_name", "unknown")),
            )
        except GpuProviderError as exc:
            logger.warning("DO hardware probe failed: %s", exc)
            return GpuHardware(gpu_model=str(instance.raw.get("gpu_name", "unknown")))

    def _ssh(self, instance: ProviderInstance, command: str, *, timeout: int = 60) -> str:
        return prov.run_ssh(
            host=instance.public_ip or "",
            username=self.creds.extra.get("ssh_username", "root"),
            command=command,
            private_key=self.creds.extra.get("ssh_private_key"),
            timeout=timeout,
        )
