"""Google Cloud Platform (Compute Engine) GPU provider driver."""

from __future__ import annotations

import logging
import re
from typing import Any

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
from backend.gpu.services.gcp_api import GcpComputeClient, ssh_public_key_from_private

logger = logging.getLogger(__name__)

_KAITHI_TAG = "kaithi-gpu-worker"
_STATE_MAP: dict[str, ProviderState] = {
    "PROVISIONING": ProviderState.PROVISIONING,
    "STAGING": ProviderState.PROVISIONING,
    "RUNNING": ProviderState.RUNNING,
    "STOPPING": ProviderState.STOPPING,
    "STOPPED": ProviderState.STOPPED,
    "TERMINATED": ProviderState.TERMINATED,
    "SUSPENDING": ProviderState.STOPPING,
    "SUSPENDED": ProviderState.STOPPED,
}


class GcpGpuProvider(GpuProvider):
    provider_name = "google_cloud"

    def _client(self, *, zone: str | None = None) -> GcpComputeClient:
        extra = self.creds.extra
        service_account_json = extra.get("service_account_json", "")
        project_id = extra.get("project_id", "")
        if not service_account_json or not project_id:
            raise GpuProviderError(
                "GCP service account JSON and project ID are required."
            )
        return GcpComputeClient(
            service_account_json=service_account_json,
            project_id=project_id,
            region=self.creds.region or extra.get("region", "us-central1"),
            zone=zone or extra.get("zone", "us-central1-a"),
        )

    def _resolve_zone(self, request: SpawnRequest) -> str:
        zone = (
            str(request.extra.get("zone") or "").strip()
            or (request.region or "").strip()
            or str(self.creds.extra.get("zone") or "").strip()
        )
        if not zone:
            raise GpuProviderError("GCP zone is required for GPU instance creation.")
        return zone

    def _instance_name(self, request: SpawnRequest) -> str:
        base = request.name or f"kaithi-gpu-{request.ref[:8] if request.ref else 'worker'}"
        cleaned = re.sub(r"[^a-z0-9-]", "-", base.lower())
        cleaned = re.sub(r"-+", "-", cleaned).strip("-")
        if not cleaned:
            cleaned = "kaithi-gpu-worker"
        if not cleaned[0].isalpha():
            cleaned = f"g{cleaned}"
        return cleaned[:63]

    # --- Validation --------------------------------------------------------

    def validate_connection(self) -> dict:
        try:
            return self._client().validate_connection()
        except GpuProviderError as exc:
            return {"ok": False, "message": str(exc), "details": {}}

    # --- Lifecycle ---------------------------------------------------------

    def create_instance(self, request: SpawnRequest) -> ProviderInstance:
        extra = self.creds.extra
        zone = self._resolve_zone(request)
        client = self._client(zone=zone)
        machine_type = request.instance_type
        category = str(request.extra.get("category", "GPU_PAID") or "GPU_PAID").upper()
        is_cpu = category in {"CPU_FREE_TIER", "CPU_PAID"}
        accelerator_type = str(request.extra.get("accelerator_type") or "").strip()
        accelerator_count = int(request.extra.get("accelerator_count") or 0)
        if not accelerator_type and not is_cpu:
            accelerator_type = str(request.extra.get("external_sku_id") or "").strip()
        if accelerator_count <= 0 and accelerator_type:
            accelerator_count = 1

        network = (extra.get("network") or "global/networks/default").strip()
        subnetwork = (extra.get("subnetwork") or "").strip()
        image = (
            extra.get("image")
            or "projects/ubuntu-os-cloud/global/images/family/ubuntu-2204-lts"
        ).strip()
        ssh_username = extra.get("ssh_username", "ubuntu")
        ssh_private_key = extra.get("ssh_private_key", "")
        worker_image = extra.get("worker_image", "kaithi-training-worker:latest")

        user_data = prov.build_user_data(
            provider=self.provider_name,
            worker_image=worker_image,
            extra_env=prov.worker_bootstrap_env(
                purpose=request.purpose.value,
                provider=self.provider_name,
            ),
        )

        metadata_items: list[dict[str, str]] = [
            {"key": "startup-script", "value": user_data},
        ]
        if ssh_private_key:
            metadata_items.append(
                {
                    "key": "ssh-keys",
                    "value": ssh_public_key_from_private(
                        ssh_private_key, username=ssh_username
                    ),
                }
            )

        network_interface: dict[str, Any] = {
            "accessConfigs": [{"type": "ONE_TO_ONE_NAT", "name": "External NAT"}],
        }
        if subnetwork:
            network_interface["subnetwork"] = subnetwork
        else:
            network_interface["network"] = network

        body: dict[str, Any] = {
            "name": self._instance_name(request),
            "machineType": f"zones/{zone}/machineTypes/{machine_type}",
            "disks": [
                {
                    "boot": True,
                    "autoDelete": True,
                    "initializeParams": {
                        "sourceImage": image,
                        "diskSizeGb": "30" if is_cpu else "100",
                    },
                }
            ],
            "networkInterfaces": [network_interface],
            "metadata": {"items": metadata_items},
            "tags": {"items": [_KAITHI_TAG, f"kaithi-ref-{request.ref[:12]}"]},
            "labels": {
                "kaithi-gpu-worker": "true",
                "kaithi-purpose": request.purpose.value.lower(),
            },
            "scheduling": {
                "onHostMaintenance": "MIGRATE" if is_cpu else "TERMINATE",
                "automaticRestart": True,
            },
        }

        if accelerator_type:
            if not client.accelerator_available(accelerator_type):
                raise GpuProviderError(
                    f"GPU accelerator '{accelerator_type}' is not available in zone {zone}."
                )
            body["guestAccelerators"] = [
                {
                    "acceleratorType": f"zones/{zone}/acceleratorTypes/{accelerator_type}",
                    "acceleratorCount": accelerator_count,
                }
            ]

        operation = client.insert_instance(body)
        instance_id = self._instance_name(request)
        logger.info(
            "GCP instance insert started name=%s zone=%s operation=%s",
            instance_id,
            zone,
            operation.get("name"),
        )
        return ProviderInstance(
            instance_id=instance_id,
            provider=self.provider_name,
            region=zone,
            instance_type=machine_type,
            state=ProviderState.PROVISIONING,
            raw={
                "gpu_name": request.gpu_name,
                "zone": zone,
                "operation": operation.get("name"),
                "accelerator_type": accelerator_type,
            },
        )

    def start_instance(self, instance_id: str) -> None:
        self._client().start_instance(instance_id)
        logger.info("Started GCP instance %s", instance_id)

    def stop_instance(self, instance_id: str) -> None:
        self._client().stop_instance(instance_id)
        logger.info("Stopped GCP instance %s", instance_id)

    def restart_instance(self, instance_id: str) -> None:
        self._client().reset_instance(instance_id)
        logger.info("Reset GCP instance %s", instance_id)

    def terminate_instance(self, instance_id: str) -> None:
        zone = self.creds.extra.get("zone")
        self._client(zone=zone).delete_instance(instance_id)
        logger.info("Deleted GCP instance %s", instance_id)

    def get_status(self, instance_id: str) -> ProviderInstance:
        zone = self.creds.extra.get("zone")
        try:
            inst = self._client(zone=zone).get_instance(instance_id)
        except Exception as exc:
            if "notFound" in str(exc):
                return ProviderInstance(
                    instance_id=instance_id,
                    provider=self.provider_name,
                    region=zone or "",
                    instance_type="",
                    state=ProviderState.TERMINATED,
                )
            raise GpuProviderError(f"GCP get instance failed: {exc}") from exc

        gcp_state = inst.get("status", "PROVISIONING")
        public_ip = None
        private_ip = None
        for nic in inst.get("networkInterfaces") or []:
            private_ip = nic.get("networkIP") or private_ip
            for access in nic.get("accessConfigs") or []:
                if access.get("natIP"):
                    public_ip = access["natIP"]
                    break

        state = _STATE_MAP.get(gcp_state, ProviderState.PROVISIONING)
        if gcp_state == "RUNNING" and public_ip:
            state = ProviderState.READY

        machine_type = inst.get("machineType", "").rsplit("/", 1)[-1]
        return ProviderInstance(
            instance_id=instance_id,
            provider=self.provider_name,
            region=inst.get("zone", "").rsplit("/", 1)[-1] or (zone or ""),
            instance_type=machine_type,
            state=state,
            public_ip=public_ip,
            private_ip=private_ip,
            raw={"gcp_status": gcp_state},
        )

    # --- Telemetry ---------------------------------------------------------

    def get_metrics(self, instance: ProviderInstance) -> GpuMetrics:
        if not instance.public_ip:
            return GpuMetrics(available=False, message="Instance has no public IP yet.")
        try:
            output = self._ssh(instance, prov.metrics_command())
            return prov.parse_metrics(output)
        except GpuProviderError as exc:
            return GpuMetrics(available=False, message=str(exc))

    def get_hardware(self, instance: ProviderInstance) -> GpuHardware:
        if not instance.public_ip:
            return GpuHardware(gpu_model=str(instance.raw.get("gpu_name", "unknown")))
        try:
            output = self._ssh(instance, prov.hardware_command())
            return prov.parse_hardware(
                output, fallback_model=str(instance.raw.get("gpu_name", "unknown"))
            )
        except GpuProviderError as exc:
            logger.warning("GCP hardware probe failed: %s", exc)
            return GpuHardware(gpu_model=str(instance.raw.get("gpu_name", "unknown")))

    def _ssh(self, instance: ProviderInstance, command: str, *, timeout: int = 60) -> str:
        return prov.run_ssh(
            host=instance.public_ip or "",
            username=self.creds.extra.get("ssh_username", "ubuntu"),
            command=command,
            private_key=self.creds.extra.get("ssh_private_key"),
            timeout=timeout,
        )
