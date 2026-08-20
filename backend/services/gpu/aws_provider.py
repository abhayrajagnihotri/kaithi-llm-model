"""AWS EC2 GPU provider."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from backend.config.settings import get_settings
from backend.services.gpu.base_provider import (
    BaseGpuProvider,
    GpuDetails,
    GpuInstanceInfo,
    GpuInstanceState,
    GpuInstanceStatus,
    ProviderCredentials,
)
from backend.services.gpu.bootstrap import build_worker_bootstrap_script, shell_export
from backend.services.gpu.ssh_utils import parse_nvidia_smi

logger = logging.getLogger(__name__)

_EC2_STATE_MAP: dict[str, GpuInstanceState] = {
    "pending": GpuInstanceState.PROVISIONING,
    "running": GpuInstanceState.RUNNING,
    "shutting-down": GpuInstanceState.STOPPING,
    "terminated": GpuInstanceState.TERMINATED,
    "stopping": GpuInstanceState.STOPPING,
    "stopped": GpuInstanceState.STOPPING,
}


class AwsGpuProvider(BaseGpuProvider):
    provider_name = "aws"

    def __init__(self, credentials: ProviderCredentials | None = None) -> None:
        settings = get_settings()
        creds = credentials or ProviderCredentials(
            provider_name="aws",
            access_key=settings.aws_access_key_id,
            secret_key=settings.aws_secret_access_key,
            region=settings.aws_region,
            extra={
                "ami_id": settings.aws_gpu_ami_id,
                "subnet_id": settings.aws_subnet_id,
                "security_group_id": settings.aws_security_group_id,
                "key_name": settings.aws_key_name,
                "iam_instance_profile": settings.aws_iam_instance_profile,
                "ssh_username": settings.aws_ssh_username or "ubuntu",
                "ssh_private_key": settings.aws_ssh_private_key,
            },
        )
        self._creds = creds
        self._poll_seconds = settings.gpu_instance_ready_timeout_seconds

    def _ec2_client(self):
        if not self._creds.access_key or not self._creds.secret_key:
            raise RuntimeError("AWS credentials are required.")
        return boto3.client(
            "ec2",
            region_name=self._creds.region or "us-east-1",
            aws_access_key_id=self._creds.access_key,
            aws_secret_access_key=self._creds.secret_key,
        )

    def create_instance(
        self,
        *,
        instance_type: str,
        region: str,
        gpu_name: str,
        job_id: str,
    ) -> GpuInstanceInfo:
        ami_id = self._creds.extra.get("ami_id", "")
        subnet_id = self._creds.extra.get("subnet_id", "")
        security_group_id = self._creds.extra.get("security_group_id", "")
        if not ami_id:
            raise RuntimeError("AWS GPU AMI ID is required.")
        if not subnet_id or not security_group_id:
            raise RuntimeError("AWS subnet and security group are required.")

        ec2 = self._ec2_client()
        instance_name = f"kaithi-gpu-{job_id}"

        user_data = self._build_user_data()
        run_params: dict[str, Any] = {
            "ImageId": ami_id,
            "InstanceType": instance_type,
            "MinCount": 1,
            "MaxCount": 1,
            "SubnetId": subnet_id,
            "SecurityGroupIds": [sg.strip() for sg in security_group_id.split(",") if sg.strip()],
            "UserData": user_data,
            "TagSpecifications": [
                {
                    "ResourceType": "instance",
                    "Tags": [
                        {"Key": "Name", "Value": instance_name},
                        {"Key": "kaithi-gpu-worker", "Value": "true"},
                        {"Key": "kaithi-training-job", "Value": job_id},
                        {"Key": "kaithi-gpu-type", "Value": gpu_name},
                    ],
                }
            ],
            "MetadataOptions": {"HttpTokens": "required", "HttpEndpoint": "enabled"},
        }
        key_name = self._creds.extra.get("key_name")
        if key_name:
            run_params["KeyName"] = key_name
        iam_profile = self._creds.extra.get("iam_instance_profile")
        if iam_profile:
            run_params["IamInstanceProfile"] = {"Name": iam_profile}

        try:
            response = ec2.run_instances(**run_params)
        except (ClientError, BotoCoreError) as exc:
            raise RuntimeError(f"AWS EC2 run_instances failed: {exc}") from exc

        instances = response.get("Instances", [])
        if not instances:
            raise RuntimeError("AWS EC2 run_instances returned no instances.")

        inst = instances[0]
        return GpuInstanceInfo(
            instance_id=inst["InstanceId"],
            provider=self.provider_name,
            region=inst.get("Placement", {}).get("AvailabilityZone", region),
            instance_type=instance_type,
            state=GpuInstanceState.PROVISIONING,
            metadata={"gpu_name": gpu_name, "job_id": job_id},
        )

    def _build_user_data(self) -> str:
        settings = get_settings()
        worker_image = settings.gpu_worker_docker_image or "kaithi-training-worker:latest"
        env_lines = [
            shell_export("TRAINING_SIMULATION", "false"),
            shell_export("GPU_PROVIDER", "aws"),
        ]
        docker_flags = "-e TRAINING_SIMULATION=false -e GPU_PROVIDER=aws "
        return build_worker_bootstrap_script(
            worker_image=worker_image,
            env_exports=env_lines,
            docker_env_flags=docker_flags,
        )

    def configure_instance(self, instance: GpuInstanceInfo) -> GpuDetails:
        return self.get_gpu_details(instance)

    def get_gpu_details(self, instance: GpuInstanceInfo) -> GpuDetails:
        if not instance.public_ip:
            return GpuDetails(gpu_model=instance.metadata.get("gpu_name", "unknown"))
        try:
            output = self.execute_command(
                instance,
                "nvidia-smi --query-gpu=name,memory.total,driver_version,cuda_version --format=csv,noheader",
                timeout=60,
            )
            parsed = parse_nvidia_smi(output)
            return GpuDetails(
                gpu_model=str(parsed.get("gpu_model", "unknown")),
                vram_gb=parsed.get("vram_gb"),  # type: ignore[arg-type]
                cuda_version=str(parsed.get("cuda_version", "")) or None,
                driver_version=str(parsed.get("driver_version", "")) or None,
                raw_output=output,
            )
        except Exception as exc:
            logger.warning("Could not fetch GPU details via SSH: %s", exc)
            return GpuDetails(gpu_model=instance.metadata.get("gpu_name", "unknown"))

    def execute_command(self, instance: GpuInstanceInfo, command: str, *, timeout: int = 300) -> str:
        from backend.services.gpu.ssh_utils import execute_ssh_command

        if not instance.public_ip:
            raise RuntimeError("Instance has no public IP for SSH.")
        return execute_ssh_command(
            host=instance.public_ip,
            username=self._creds.extra.get("ssh_username", "ubuntu"),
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
        deadline = time.time() + self._poll_seconds
        while time.time() < deadline:
            try:
                if instance.public_ip:
                    self.execute_command(
                        instance,
                        "test -f /var/log/kaithi-gpu-worker-ready && curl -sf http://localhost:8080/health",
                        timeout=30,
                    )
                    return
            except Exception:
                pass
            time.sleep(15)
        logger.info("Worker bootstrap initiated via user-data for %s", instance.instance_id)

    def get_instance_status(self, instance_id: str) -> GpuInstanceStatus:
        ec2 = self._ec2_client()
        try:
            response = ec2.describe_instances(InstanceIds=[instance_id])
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code == "InvalidInstanceID.NotFound":
                return GpuInstanceStatus(
                    instance_id=instance_id,
                    state=GpuInstanceState.TERMINATED,
                    message="Instance not found",
                )
            raise RuntimeError(f"AWS describe_instances failed: {exc}") from exc

        reservations = response.get("Reservations", [])
        if not reservations or not reservations[0].get("Instances"):
            return GpuInstanceStatus(
                instance_id=instance_id,
                state=GpuInstanceState.TERMINATED,
                message="Instance not found",
            )

        ec2_instance = reservations[0]["Instances"][0]
        state_name = ec2_instance.get("State", {}).get("Name", "pending")
        public_ip = ec2_instance.get("PublicIpAddress")
        state = _EC2_STATE_MAP.get(state_name, GpuInstanceState.PROVISIONING)

        if state_name in {"terminated", "shutting-down"}:
            return GpuInstanceStatus(
                instance_id=instance_id,
                state=GpuInstanceState.TERMINATED,
                message=json.dumps({"ec2_state": state_name}),
                public_ip=public_ip,
            )

        if state_name == "running" and public_ip:
            checks_ok = self._status_checks_passed(ec2, instance_id)
            state = GpuInstanceState.READY if checks_ok else GpuInstanceState.RUNNING

        return GpuInstanceStatus(
            instance_id=instance_id,
            state=state,
            message=json.dumps({"ec2_state": state_name, "ip": public_ip}),
            public_ip=public_ip,
        )

    @staticmethod
    def _status_checks_passed(ec2, instance_id: str) -> bool:
        try:
            response = ec2.describe_instance_status(
                InstanceIds=[instance_id],
                IncludeAllInstances=True,
            )
        except (ClientError, BotoCoreError):
            return False
        statuses = response.get("InstanceStatuses", [])
        if not statuses:
            return False
        status = statuses[0]
        return (
            status.get("SystemStatus", {}).get("Status") == "ok"
            and status.get("InstanceStatus", {}).get("Status") == "ok"
        )

    def terminate_instance(self, instance_id: str) -> None:
        ec2 = self._ec2_client()
        try:
            ec2.terminate_instances(InstanceIds=[instance_id])
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code not in {"InvalidInstanceID.NotFound", "InvalidInstanceID.Malformed"}:
                raise RuntimeError(f"AWS terminate_instances failed: {exc}") from exc
        logger.info("Terminated AWS EC2 GPU instance %s", instance_id)
