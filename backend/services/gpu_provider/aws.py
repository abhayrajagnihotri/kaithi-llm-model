"""AWS EC2 GPU provider — provisions GPU instances and dispatches jobs via Celery."""

from __future__ import annotations

import json
import logging
import textwrap
import time
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from backend.config.settings import get_settings
from backend.services.gpu_provider.base import (
    GpuInstance,
    GpuInstanceState,
    GpuInstanceStatus,
    GpuProvider,
)

logger = logging.getLogger(__name__)

_EC2_STATE_MAP: dict[str, GpuInstanceState] = {
    "pending": GpuInstanceState.PROVISIONING,
    "running": GpuInstanceState.RUNNING,
    "shutting-down": GpuInstanceState.STOPPING,
    "terminated": GpuInstanceState.TERMINATED,
    "stopping": GpuInstanceState.STOPPING,
    "stopped": GpuInstanceState.STOPPING,
}

_TERMINAL_EC2_STATES = {"terminated", "shutting-down"}


class AwsGpuProvider(GpuProvider):
    """Provision AWS EC2 GPU instances and dispatch training via shared Celery."""

    provider_name = "aws"

    def __init__(self) -> None:
        settings = get_settings()
        self._access_key = settings.aws_access_key_id
        self._secret_key = settings.aws_secret_access_key
        self._region = settings.aws_region
        self._instance_type = settings.aws_gpu_instance_type
        self._ami_id = settings.aws_gpu_ami_id
        self._instance_name = settings.aws_gpu_instance_name
        self._subnet_id = settings.aws_subnet_id
        self._security_group_id = settings.aws_security_group_id
        self._key_name = settings.aws_key_name
        self._iam_instance_profile = settings.aws_iam_instance_profile
        self._poll_seconds = settings.gpu_instance_ready_timeout_seconds
        self._active_instance: GpuInstance | None = None

    def _ec2_client(self):
        self._validate_credentials()
        return boto3.client(
            "ec2",
            region_name=self._region,
            aws_access_key_id=self._access_key,
            aws_secret_access_key=self._secret_key,
        )

    def _validate_credentials(self) -> None:
        if not self._access_key or not self._secret_key:
            raise RuntimeError(
                "AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY are required when GPU_PROVIDER=aws."
            )

    def _validate_provision_config(self) -> None:
        if not self._ami_id:
            raise RuntimeError("AWS_GPU_AMI_ID is required when GPU_PROVIDER=aws.")
        if not self._subnet_id:
            raise RuntimeError("AWS_SUBNET_ID is required to launch EC2 GPU instances.")
        if not self._security_group_id:
            raise RuntimeError("AWS_SECURITY_GROUP_ID is required to launch EC2 GPU instances.")

    def _find_existing_instance(self, ec2) -> dict[str, Any] | None:
        response = ec2.describe_instances(
            Filters=[
                {"Name": "tag:Name", "Values": [self._instance_name]},
                {"Name": "tag:kaithi-gpu-worker", "Values": ["true"]},
                {
                    "Name": "instance-state-name",
                    "Values": ["pending", "running", "stopping", "stopped"],
                },
            ]
        )
        for reservation in response.get("Reservations", []):
            for instance in reservation.get("Instances", []):
                return instance
        return None

    @staticmethod
    def _extract_ip(instance: dict[str, Any]) -> tuple[str | None, str | None]:
        public_ip = instance.get("PublicIpAddress")
        private_ip = instance.get("PrivateIpAddress")
        return public_ip, private_ip

    def _reservation_to_instance(self, instance: dict[str, Any]) -> GpuInstance:
        state_name = instance.get("State", {}).get("Name", "pending")
        state = _EC2_STATE_MAP.get(state_name, GpuInstanceState.PROVISIONING)
        public_ip, private_ip = self._extract_ip(instance)

        if state_name == "running" and public_ip:
            state = GpuInstanceState.READY

        return GpuInstance(
            instance_id=instance["InstanceId"],
            provider=self.provider_name,
            region=instance.get("Placement", {}).get("AvailabilityZone", self._region),
            size=instance.get("InstanceType", self._instance_type),
            public_ip=public_ip,
            private_ip=private_ip,
            state=state,
            metadata={
                "instance_name": self._instance_name,
                "ami_id": instance.get("ImageId", self._ami_id),
                "ec2_state": state_name,
            },
        )

    def create_gpu_instance(self) -> GpuInstance:
        self._validate_credentials()
        self._validate_provision_config()

        if (
            self._active_instance
            and self._active_instance.state != GpuInstanceState.TERMINATED
        ):
            status = self.get_instance_status(self._active_instance.instance_id)
            if status.state != GpuInstanceState.TERMINATED:
                self._active_instance.state = status.state
                self._active_instance.public_ip = status.public_ip
                return self._active_instance

        ec2 = self._ec2_client()

        existing = self._find_existing_instance(ec2)
        if existing:
            instance = self._reservation_to_instance(existing)
            self._active_instance = instance
            logger.info("Reusing AWS EC2 GPU instance %s", instance.instance_id)
            return instance

        user_data = self._build_user_data()
        run_params: dict[str, Any] = {
            "ImageId": self._ami_id,
            "InstanceType": self._instance_type,
            "MinCount": 1,
            "MaxCount": 1,
            "SubnetId": self._subnet_id,
            "SecurityGroupIds": self._parse_security_groups(),
            "UserData": user_data,
            "TagSpecifications": [
                {
                    "ResourceType": "instance",
                    "Tags": [
                        {"Key": "Name", "Value": self._instance_name},
                        {"Key": "kaithi-gpu-worker", "Value": "true"},
                        {"Key": "kaithi-training", "Value": "true"},
                    ],
                }
            ],
            "MetadataOptions": {"HttpTokens": "required", "HttpEndpoint": "enabled"},
        }
        if self._key_name:
            run_params["KeyName"] = self._key_name
        if self._iam_instance_profile:
            run_params["IamInstanceProfile"] = {"Name": self._iam_instance_profile}

        try:
            response = ec2.run_instances(**run_params)
        except (ClientError, BotoCoreError) as exc:
            raise RuntimeError(f"AWS EC2 run_instances failed: {exc}") from exc

        instances = response.get("Instances", [])
        if not instances:
            raise RuntimeError("AWS EC2 run_instances returned no instances.")

        instance = self._reservation_to_instance(instances[0])
        self._active_instance = instance
        logger.info("Created AWS EC2 GPU instance %s", instance.instance_id)
        return instance

    def _parse_security_groups(self) -> list[str]:
        return [sg.strip() for sg in self._security_group_id.split(",") if sg.strip()]

    def configure_environment(self, *, job_db_id: str) -> dict[str, str]:
        settings = get_settings()
        env = {
            "TRAINING_JOB_ID": job_db_id,
            "TRAINING_SIMULATION": "false",
            "GPU_PROVIDER": "aws",
            "AWS_REGION": self._region,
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

    def _shell_export(self, key: str, value: str) -> str:
        escaped = value.replace("'", "'\"'\"'")
        return f"export {key}='{escaped}'"

    def _build_user_data(self) -> str:
        """EC2 UserData bootstrap: Docker, NVIDIA Container Toolkit, Celery GPU worker."""
        settings = get_settings()
        worker_image = settings.gpu_worker_docker_image or "kaithi-gpu-worker:latest"

        env_lines = [
            self._shell_export("TRAINING_SIMULATION", "false"),
            self._shell_export("GPU_PROVIDER", "aws"),
            self._shell_export("AWS_REGION", self._region),
            self._shell_export("DATABASE_URL", settings.database_url),
            self._shell_export("REDIS_URL", settings.redis_url),
            self._shell_export("CELERY_BROKER_URL", settings.broker_url),
            self._shell_export("CELERY_RESULT_BACKEND", settings.result_backend),
            self._shell_export("STORAGE_BACKEND", settings.resolved_storage_backend),
            self._shell_export("STORAGE_PROVIDER", settings.resolved_storage_provider),
        ]
        if settings.resolved_s3_access_key:
            env_lines.extend(
                [
                    self._shell_export("S3_ACCESS_KEY", settings.resolved_s3_access_key),
                    self._shell_export("S3_SECRET_KEY", settings.resolved_s3_secret_key),
                    self._shell_export("S3_BUCKET", settings.resolved_s3_bucket),
                    self._shell_export("S3_REGION", settings.resolved_s3_region),
                    self._shell_export("S3_ENDPOINT", settings.resolved_s3_endpoint),
                ]
            )

        env_block = "\n".join(env_lines)
        docker_env_flags = " ".join(
            f"-e {key} " for key in (
                "TRAINING_SIMULATION",
                "GPU_PROVIDER",
                "AWS_REGION",
                "DATABASE_URL",
                "REDIS_URL",
                "CELERY_BROKER_URL",
                "CELERY_RESULT_BACKEND",
                "STORAGE_BACKEND",
                "STORAGE_PROVIDER",
                "S3_ACCESS_KEY",
                "S3_SECRET_KEY",
                "S3_BUCKET",
                "S3_REGION",
                "S3_ENDPOINT",
            )
        )

        return textwrap.dedent(
            f"""\
            #!/bin/bash
            set -euxo pipefail
            exec > /var/log/kaithi-gpu-bootstrap.log 2>&1

            {env_block}

            if command -v nvidia-smi >/dev/null 2>&1; then
              echo "NVIDIA driver detected"
              nvidia-smi || true
            else
              echo "WARNING: nvidia-smi not found — use a GPU-enabled AMI (e.g. AWS Deep Learning AMI)"
            fi

            if ! command -v docker >/dev/null 2>&1; then
              curl -fsSL https://get.docker.com | sh
            fi
            systemctl enable docker
            systemctl start docker

            if ! dpkg -s nvidia-container-toolkit >/dev/null 2>&1; then
              distribution=$(. /etc/os-release; echo "${{ID}}${{VERSION_ID}}")
              curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \\
                | gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
              curl -s -L "https://nvidia.github.io/libnvidia-container/${{distribution}}/libnvidia-container.list" \\
                | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \\
                | tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
              apt-get update
              apt-get install -y nvidia-container-toolkit
              nvidia-ctk runtime configure --runtime=docker
              systemctl restart docker
            fi

            docker rm -f kaithi-gpu-worker 2>/dev/null || true
            docker pull {worker_image} || true
            docker run -d --restart unless-stopped --gpus all \\
              --name kaithi-gpu-worker \\
              {docker_env_flags}\\
              {worker_image} \\
              celery -A backend.workers.celery_app.celery_app worker --loglevel=info

            touch /var/log/kaithi-gpu-worker-ready
            """
        )

    def deploy_training_worker(self, instance: GpuInstance, env: dict[str, str]) -> None:
        """Wait until EC2 instance is running and status checks pass."""
        deadline = time.time() + self._poll_seconds
        while time.time() < deadline:
            status = self.get_instance_status(instance.instance_id)
            instance.state = status.state
            instance.public_ip = status.public_ip
            if status.state == GpuInstanceState.READY:
                logger.info(
                    "AWS EC2 GPU instance %s is ready at %s",
                    instance.instance_id,
                    status.public_ip,
                )
                return
            if status.state == GpuInstanceState.TERMINATED:
                raise RuntimeError(
                    f"AWS EC2 instance {instance.instance_id} terminated during bootstrap."
                )
            time.sleep(15)

        raise RuntimeError(
            f"AWS EC2 instance {instance.instance_id} did not become ready "
            f"within {self._poll_seconds}s."
        )

    def submit_training_job(self, job_db_id: str, instance: GpuInstance) -> None:
        from backend.workers.gpu_training_tasks import run_gpu_training_job

        run_gpu_training_job.delay(job_db_id)
        logger.info(
            "Submitted training job %s to Celery (AWS instance %s @ %s)",
            job_db_id,
            instance.instance_id,
            instance.public_ip,
        )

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
        public_ip, _ = self._extract_ip(ec2_instance)
        state = _EC2_STATE_MAP.get(state_name, GpuInstanceState.PROVISIONING)

        if state_name in _TERMINAL_EC2_STATES:
            return GpuInstanceStatus(
                instance_id=instance_id,
                state=GpuInstanceState.TERMINATED,
                message=json.dumps({"ec2_state": state_name}),
                public_ip=public_ip,
            )

        if state_name == "running":
            checks_ok = self._status_checks_passed(ec2, instance_id)
            if public_ip and checks_ok:
                state = GpuInstanceState.READY
            else:
                state = GpuInstanceState.RUNNING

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
        system_ok = status.get("SystemStatus", {}).get("Status") == "ok"
        instance_ok = status.get("InstanceStatus", {}).get("Status") == "ok"
        return system_ok and instance_ok

    def terminate_instance(self, instance_id: str) -> None:
        ec2 = self._ec2_client()
        try:
            ec2.terminate_instances(InstanceIds=[instance_id])
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in {"InvalidInstanceID.NotFound", "InvalidInstanceID.Malformed"}:
                logger.warning("AWS instance %s already terminated or not found.", instance_id)
            else:
                raise RuntimeError(f"AWS terminate_instances failed: {exc}") from exc

        if self._active_instance and self._active_instance.instance_id == instance_id:
            self._active_instance.state = GpuInstanceState.TERMINATED
            self._active_instance = None

        logger.info("Terminated AWS EC2 GPU instance %s", instance_id)
