"""RunPod GPU pod provider driver (GraphQL API)."""

from __future__ import annotations

import logging
import time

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

logger = logging.getLogger(__name__)

_RUNPOD_API = "https://api.runpod.io/graphql"
_STATE_MAP: dict[str, ProviderState] = {
    "CREATED": ProviderState.PROVISIONING,
    "RUNNING": ProviderState.RUNNING,
    "EXITED": ProviderState.STOPPED,
    "TERMINATED": ProviderState.TERMINATED,
}


class RunPodGpuProvider(GpuProvider):
    provider_name = "runpod"

    def _graphql(self, query: str, variables: dict | None = None) -> dict:
        self.creds.require("api_token")
        headers = {
            "Authorization": f"Bearer {self.creds.api_token}",
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(timeout=60.0) as client:
                response = client.post(
                    _RUNPOD_API,
                    headers=headers,
                    json={"query": query, "variables": variables or {}},
                )
        except httpx.HTTPError as exc:
            raise GpuProviderError(f"RunPod request failed: {exc}") from exc
        if response.status_code >= 400:
            raise GpuProviderError(
                f"RunPod API error ({response.status_code}): {response.text[:400]}"
            )
        data = response.json()
        if data.get("errors"):
            raise GpuProviderError(f"RunPod GraphQL error: {data['errors']}")
        return data.get("data", {})

    # --- Validation --------------------------------------------------------

    def validate_connection(self) -> dict:
        """Confirm the API key via the GraphQL ``myself`` query."""
        self.creds.require("api_token")
        query = """
        query { myself { id email clientBalance } }
        """
        try:
            myself = self._graphql(query).get("myself") or {}
        except GpuProviderError as exc:
            return {"ok": False, "message": str(exc), "details": {}}
        if not myself:
            return {"ok": False, "message": "RunPod returned no account for this key.", "details": {}}
        return {
            "ok": True,
            "message": "RunPod API key valid.",
            "details": {
                "id": myself.get("id"),
                "email": myself.get("email"),
                "client_balance": myself.get("clientBalance"),
            },
        }

    # --- Lifecycle ---------------------------------------------------------

    def create_instance(self, request: SpawnRequest) -> ProviderInstance:
        extra = self.creds.extra
        docker_image = extra.get("worker_image", "kaithi-training-worker:latest")
        mutation = """
        mutation createPod($input: PodFindAndDeployOnDemandInput!) {
          podFindAndDeployOnDemand(input: $input) {
            id
            desiredStatus
          }
        }
        """
        pod_input: dict = {
            "cloudType": "ALL",
            "gpuCount": 1,
            "volumeInGb": 50,
            "containerDiskInGb": 50,
            "minVcpuCount": 4,
            "minMemoryInGb": 16,
            "gpuTypeId": request.instance_type,
            "name": request.name or f"kaithi-gpu-{request.ref}",
            "imageName": docker_image,
            "ports": "8080/http",
            "volumeMountPath": "/workspace",
            "env": [
                {"key": "TRAINING_SIMULATION", "value": "false"},
                {"key": "GPU_PROVIDER", "value": "runpod"},
                {"key": "GPU_PURPOSE", "value": request.purpose.value},
            ],
        }
        if extra.get("template_id"):
            pod_input["templateId"] = extra["template_id"]

        pod = self._graphql(mutation, {"input": pod_input}).get("podFindAndDeployOnDemand")
        if not pod:
            raise GpuProviderError("RunPod pod creation returned no pod.")
        return ProviderInstance(
            instance_id=pod["id"],
            provider=self.provider_name,
            region=request.region or "global",
            instance_type=request.instance_type,
            state=ProviderState.PROVISIONING,
            raw={"gpu_name": request.gpu_name, "gpu_count": 1},
        )

    def start_instance(self, instance_id: str) -> None:
        mutation = """
        mutation resumePod($podId: String!, $gpuCount: Int!) {
          podResume(input: { podId: $podId, gpuCount: $gpuCount }) { id desiredStatus }
        }
        """
        self._graphql(mutation, {"podId": instance_id, "gpuCount": 1})
        logger.info("Resumed RunPod pod %s", instance_id)

    def stop_instance(self, instance_id: str) -> None:
        mutation = """
        mutation stopPod($podId: String!) {
          podStop(input: { podId: $podId }) { id desiredStatus }
        }
        """
        self._graphql(mutation, {"podId": instance_id})
        logger.info("Stopped RunPod pod %s", instance_id)

    def restart_instance(self, instance_id: str) -> None:
        # RunPod has no reboot primitive; stop then resume.
        self.stop_instance(instance_id)
        time.sleep(3)
        self.start_instance(instance_id)

    def terminate_instance(self, instance_id: str) -> None:
        mutation = """
        mutation terminatePod($podId: String!) { podTerminate(input: { podId: $podId }) }
        """
        self._graphql(mutation, {"podId": instance_id})
        logger.info("Terminated RunPod pod %s", instance_id)

    def list_instances(self, *, tag: str = "kaithi-gpu-worker") -> list[ProviderInstance]:
        query = """
        query listPods {
          myself {
            pods {
              id
              desiredStatus
              name
              runtime {
                ports { ip isIpPublic privatePort }
              }
            }
          }
        }
        """
        try:
            pods = (self._graphql(query).get("myself") or {}).get("pods") or []
        except GpuProviderError:
            return []
        instances: list[ProviderInstance] = []
        for pod in pods:
            name = str(pod.get("name") or "")
            if not name.startswith("kaithi-gpu"):
                continue
            desired = pod.get("desiredStatus", "CREATED")
            state = _STATE_MAP.get(desired, ProviderState.PROVISIONING)
            public_ip = None
            for port in (pod.get("runtime") or {}).get("ports") or []:
                if port.get("isIpPublic"):
                    public_ip = port.get("ip")
                    break
            instances.append(
                ProviderInstance(
                    instance_id=str(pod.get("id")),
                    provider=self.provider_name,
                    region="global",
                    instance_type="",
                    state=state,
                    public_ip=public_ip,
                    raw={"desiredStatus": desired, "name": pod.get("name")},
                )
            )
        return instances

    def _fetch_pod(self, pod_id: str) -> dict:
        query = """
        query getPod($podId: String!) {
          pod(input: { podId: $podId }) {
            id
            desiredStatus
            runtime {
              ports { ip isIpPublic privatePort publicPort type }
              gpus { id gpuUtilPercent memoryUtilPercent }
            }
          }
        }
        """
        return self._graphql(query, {"podId": pod_id}).get("pod") or {}

    def get_status(self, instance_id: str) -> ProviderInstance:
        pod = self._fetch_pod(instance_id)
        if not pod:
            return ProviderInstance(
                instance_id=instance_id,
                provider=self.provider_name,
                region="global",
                instance_type="",
                state=ProviderState.TERMINATED,
            )
        desired = pod.get("desiredStatus", "CREATED")
        state = _STATE_MAP.get(desired, ProviderState.PROVISIONING)
        public_ip = None
        for port in (pod.get("runtime") or {}).get("ports") or []:
            if port.get("isIpPublic") and port.get("privatePort") == 8080:
                public_ip = port.get("ip")
                break
        if desired == "RUNNING" and public_ip:
            state = ProviderState.READY
        return ProviderInstance(
            instance_id=instance_id,
            provider=self.provider_name,
            region="global",
            instance_type="",
            state=state,
            public_ip=public_ip,
            raw={"desiredStatus": desired},
        )

    # --- Telemetry ---------------------------------------------------------

    def get_metrics(self, instance: ProviderInstance) -> GpuMetrics:
        pod = self._fetch_pod(instance.instance_id)
        gpus = (pod.get("runtime") or {}).get("gpus") or []
        if not gpus:
            return GpuMetrics(available=False, message="RunPod runtime metrics not available yet.")
        gpu = gpus[0]
        return GpuMetrics(
            gpu_utilization_pct=_num(gpu.get("gpuUtilPercent")),
            memory_used_mb=None,
            memory_total_mb=None,
            raw={"memory_util_pct": gpu.get("memoryUtilPercent")},
        )

    def get_hardware(self, instance: ProviderInstance) -> GpuHardware:
        return GpuHardware(gpu_model=str(instance.raw.get("gpu_name", "RunPod GPU")))


def _num(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
