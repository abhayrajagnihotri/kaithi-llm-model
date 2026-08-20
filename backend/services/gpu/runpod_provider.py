"""RunPod GPU pod provider."""

from __future__ import annotations

import json
import logging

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

logger = logging.getLogger(__name__)

_RUNPOD_API = "https://api.runpod.io/graphql"
_STATE_MAP = {
    "CREATED": GpuInstanceState.PROVISIONING,
    "RUNNING": GpuInstanceState.RUNNING,
    "EXITED": GpuInstanceState.STOPPING,
    "TERMINATED": GpuInstanceState.TERMINATED,
}


class RunPodGpuProvider(BaseGpuProvider):
    provider_name = "runpod"

    def __init__(self, credentials: ProviderCredentials | None = None) -> None:
        settings = get_settings()
        creds = credentials or ProviderCredentials(
            provider_name="runpod",
            api_token=settings.runpod_api_key,
            extra={
                "template_id": settings.runpod_template_id,
                "docker_image": settings.gpu_worker_docker_image or "kaithi-training-worker:latest",
            },
        )
        self._creds = creds
        self._poll_seconds = settings.gpu_instance_ready_timeout_seconds

    def _graphql(self, query: str, variables: dict | None = None) -> dict:
        if not self._creds.api_token:
            raise RuntimeError("RunPod API key is required.")
        headers = {
            "Authorization": f"Bearer {self._creds.api_token}",
            "Content-Type": "application/json",
        }
        payload = {"query": query, "variables": variables or {}}
        with httpx.Client(timeout=60.0) as client:
            response = client.post(_RUNPOD_API, headers=headers, json=payload)
        if response.status_code >= 400:
            raise RuntimeError(f"RunPod API error ({response.status_code}): {response.text[:500]}")
        data = response.json()
        if data.get("errors"):
            raise RuntimeError(f"RunPod GraphQL error: {data['errors']}")
        return data.get("data", {})

    def create_instance(
        self,
        *,
        instance_type: str,
        region: str,
        gpu_name: str,
        job_id: str,
    ) -> GpuInstanceInfo:
        docker_image = self._creds.extra.get("docker_image", "kaithi-training-worker:latest")
        template_id = self._creds.extra.get("template_id")

        mutation = """
        mutation createPod($input: PodFindAndDeployOnDemandInput!) {
          podFindAndDeployOnDemand(input: $input) {
            id
            desiredStatus
            machine { podHostId }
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
            "gpuTypeId": instance_type,
            "name": f"kaithi-gpu-{job_id}",
            "imageName": docker_image,
            "dockerArgs": "",
            "ports": "8080/http",
            "volumeMountPath": "/workspace",
            "env": [
                {"key": "TRAINING_SIMULATION", "value": "false"},
                {"key": "GPU_PROVIDER", "value": "runpod"},
            ],
        }
        if template_id:
            pod_input["templateId"] = template_id

        data = self._graphql(mutation, {"input": pod_input})
        pod = data.get("podFindAndDeployOnDemand")
        if not pod:
            raise RuntimeError("RunPod pod creation returned no pod.")

        return GpuInstanceInfo(
            instance_id=pod["id"],
            provider=self.provider_name,
            region=region or "global",
            instance_type=instance_type,
            state=GpuInstanceState.PROVISIONING,
            metadata={"gpu_name": gpu_name, "job_id": job_id},
        )

    def _fetch_pod(self, pod_id: str) -> dict:
        query = """
        query getPod($podId: String!) {
          pod(input: { podId: $podId }) {
            id
            desiredStatus
            runtime {
              uptimeInSeconds
              ports { ip isIpPublic privatePort publicPort type }
              gpus { id gpuUtilPercent memoryUtilPercent }
            }
            machine { podHostId }
          }
        }
        """
        data = self._graphql(query, {"podId": pod_id})
        return data.get("pod") or {}

    def configure_instance(self, instance: GpuInstanceInfo) -> GpuDetails:
        return self.get_gpu_details(instance)

    def get_gpu_details(self, instance: GpuInstanceInfo) -> GpuDetails:
        pod = self._fetch_pod(instance.instance_id)
        gpus = (pod.get("runtime") or {}).get("gpus") or []
        gpu_model = instance.metadata.get("gpu_name", "RunPod GPU")
        if gpus:
            gpu_model = f"{gpu_model} (util={gpus[0].get('gpuUtilPercent', 0)}%)"
        return GpuDetails(gpu_model=str(gpu_model), raw_output=json.dumps(pod))

    def execute_command(self, instance: GpuInstanceInfo, command: str, *, timeout: int = 300) -> str:
        raise NotImplementedError(
            "RunPod command execution uses the training worker HTTP API, not SSH."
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
        pod = self._fetch_pod(instance_id)
        if not pod:
            return GpuInstanceStatus(
                instance_id=instance_id,
                state=GpuInstanceState.TERMINATED,
                message="Pod not found",
            )

        desired = pod.get("desiredStatus", "CREATED")
        state = _STATE_MAP.get(desired, GpuInstanceState.PROVISIONING)
        public_ip = None
        runtime = pod.get("runtime") or {}
        for port in runtime.get("ports") or []:
            if port.get("isIpPublic") and port.get("privatePort") == 8080:
                public_ip = port.get("ip")
                break

        if desired == "RUNNING" and public_ip:
            state = GpuInstanceState.READY

        return GpuInstanceStatus(
            instance_id=instance_id,
            state=state,
            message=json.dumps({"desiredStatus": desired, "ip": public_ip}),
            public_ip=public_ip,
        )

    def terminate_instance(self, instance_id: str) -> None:
        mutation = """
        mutation terminatePod($podId: String!) {
          podTerminate(input: { podId: $podId })
        }
        """
        self._graphql(mutation, {"podId": instance_id})
        logger.info("Terminated RunPod GPU pod %s", instance_id)
