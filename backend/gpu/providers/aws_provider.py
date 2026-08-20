"""AWS EC2 GPU provider driver."""

from __future__ import annotations

import logging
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

logger = logging.getLogger(__name__)

_STATE_MAP: dict[str, ProviderState] = {
    "pending": ProviderState.PROVISIONING,
    "running": ProviderState.RUNNING,
    "shutting-down": ProviderState.STOPPING,
    "stopping": ProviderState.STOPPING,
    "stopped": ProviderState.STOPPED,
    "terminated": ProviderState.TERMINATED,
}

# EC2 RunInstances error codes -> actionable, UI-friendly messages.
_RUN_INSTANCES_ERROR_MESSAGES: dict[str, str] = {
    "InsufficientInstanceCapacity": (
        "AWS has insufficient capacity for this instance type in the selected "
        "region/AZ. Try another region or instance type."
    ),
    "InstanceLimitExceeded": (
        "EC2 instance limit reached for this region. Request a quota increase or "
        "terminate unused instances."
    ),
    "VcpuLimitExceeded": (
        "EC2 vCPU quota exceeded for this instance family. Request a service quota "
        "increase in the AWS console."
    ),
    "InvalidAMIID.NotFound": "The configured AMI was not found in this region.",
    "InvalidAMIID.Malformed": "The configured AMI ID is malformed.",
    "InvalidAMIID.Unavailable": "The configured AMI is unavailable in this region.",
    "InvalidSubnetID.NotFound": "The configured subnet was not found in this region.",
    "InvalidSubnet": "The configured subnet is invalid for this region.",
    "InvalidGroup.NotFound": "The configured security group was not found.",
    "InvalidSecurityGroupID.NotFound": "The configured security group was not found.",
    "InvalidKeyPair.NotFound": "The configured EC2 key pair was not found in this region.",
    "UnauthorizedOperation": (
        "AWS denied this operation. The IAM principal lacks ec2:RunInstances "
        "permission (or a required resource permission)."
    ),
    "AccessDenied": "AWS denied access. Check the IAM permissions for this principal.",
    "Unsupported": (
        "This instance type is not supported in the selected region/AZ. Choose a "
        "different region or instance type."
    ),
}


def _friendly_run_instances_error(exc: Exception) -> str:
    """Translate a boto3 ClientError into an actionable message."""
    code = ""
    message = str(exc)
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        error = response.get("Error", {}) or {}
        code = str(error.get("Code", "") or "")
        message = str(error.get("Message", "") or message)

    friendly = _RUN_INSTANCES_ERROR_MESSAGES.get(code)
    if friendly:
        return f"{friendly} (AWS: {code})"
    # Instance type availability surfaces under a few generic codes.
    if code in {"InvalidParameterValue", "InvalidParameterCombination"} and (
        "instance type" in message.lower() or "instancetype" in message.lower()
    ):
        return (
            "This instance type is not available in the selected region. "
            f"(AWS: {code}: {message})"
        )
    if code:
        return f"AWS run_instances failed ({code}): {message}"
    return f"AWS run_instances failed: {message}"


class AwsGpuProvider(GpuProvider):
    provider_name = "aws"

    def _boto3(self):
        try:
            import boto3
        except ImportError as exc:  # pragma: no cover
            raise GpuProviderError("boto3 is required for the AWS provider.") from exc
        return boto3

    def _client(self, service: str = "ec2"):
        self.creds.require("access_key", "secret_key")
        return self._boto3().client(
            service,
            region_name=self.creds.region or "us-east-1",
            aws_access_key_id=self.creds.access_key,
            aws_secret_access_key=self.creds.secret_key,
        )

    # --- Validation --------------------------------------------------------

    def validate_connection(self) -> dict:
        """Confirm credentials via STS GetCallerIdentity, then EC2 region reachability."""
        from botocore.exceptions import BotoCoreError, ClientError

        self.creds.require("access_key", "secret_key")
        region = self.creds.region or "us-east-1"
        try:
            identity = self._client("sts").get_caller_identity()
            # Confirm the configured region is reachable + EC2 is authorised.
            self._client("ec2").describe_availability_zones(
                Filters=[{"Name": "region-name", "Values": [region]}]
            )
        except (ClientError, BotoCoreError) as exc:
            return {"ok": False, "message": f"AWS authentication failed: {exc}", "details": {}}

        return {
            "ok": True,
            "message": "AWS credentials valid.",
            "details": {
                "account": identity.get("Account"),
                "arn": identity.get("Arn"),
                "region": region,
            },
        }

    # --- Lifecycle ---------------------------------------------------------

    def create_instance(self, request: SpawnRequest) -> ProviderInstance:
        from botocore.exceptions import BotoCoreError, ClientError

        extra = self.creds.extra
        category = str(request.extra.get("category", "GPU_PAID") or "GPU_PAID").upper()
        is_cpu = category in {"CPU_FREE_TIER", "CPU_PAID"}
        # CPU compute can use a lightweight CPU AMI when configured; otherwise
        # fall back to the standard (GPU) AMI.
        ami_id = (extra.get("cpu_ami_id") if is_cpu else "") or extra.get("ami_id")
        subnet_id = extra.get("subnet_id")
        sg_id = extra.get("security_group_id")
        if not ami_id:
            raise GpuProviderError("AWS AMI ID is required (extra.ami_id).")
        if not subnet_id or not sg_id:
            raise GpuProviderError("AWS subnet_id and security_group_id are required.")

        ec2 = self._client()
        worker_image = extra.get("worker_image", "kaithi-training-worker:latest")
        user_data = prov.build_user_data(
            provider=self.provider_name,
            worker_image=worker_image,
            extra_env=prov.worker_bootstrap_env(
                purpose=request.purpose.value,
                provider=self.provider_name,
            ),
        )
        params: dict[str, Any] = {
            "ImageId": ami_id,
            "InstanceType": request.instance_type,
            "MinCount": 1,
            "MaxCount": 1,
            "SubnetId": subnet_id,
            "SecurityGroupIds": [s.strip() for s in sg_id.split(",") if s.strip()],
            "UserData": user_data,
            "TagSpecifications": [
                {
                    "ResourceType": "instance",
                    "Tags": [
                        {"Key": "Name", "Value": request.name or f"kaithi-gpu-{request.ref}"},
                        {"Key": "kaithi-gpu-worker", "Value": "true"},
                        {"Key": "kaithi-purpose", "Value": request.purpose.value},
                        {"Key": "kaithi-ref", "Value": request.ref},
                    ],
                }
            ],
            "MetadataOptions": {"HttpTokens": "required", "HttpEndpoint": "enabled"},
        }
        if extra.get("key_name"):
            params["KeyName"] = extra["key_name"]
        if extra.get("iam_instance_profile"):
            params["IamInstanceProfile"] = {"Name": extra["iam_instance_profile"]}

        try:
            response = ec2.run_instances(**params)
        except (ClientError, BotoCoreError) as exc:
            raise GpuProviderError(_friendly_run_instances_error(exc)) from exc

        instances = response.get("Instances", [])
        if not instances:
            raise GpuProviderError("AWS run_instances returned no instances.")
        inst = instances[0]
        return ProviderInstance(
            instance_id=inst["InstanceId"],
            provider=self.provider_name,
            region=inst.get("Placement", {}).get("AvailabilityZone", request.region),
            instance_type=request.instance_type,
            state=ProviderState.PROVISIONING,
            raw={"gpu_name": request.gpu_name},
        )

    def start_instance(self, instance_id: str) -> None:
        self._client().start_instances(InstanceIds=[instance_id])
        logger.info("Started AWS EC2 instance %s", instance_id)

    def stop_instance(self, instance_id: str) -> None:
        self._client().stop_instances(InstanceIds=[instance_id])
        logger.info("Stopped AWS EC2 instance %s", instance_id)

    def restart_instance(self, instance_id: str) -> None:
        self._client().reboot_instances(InstanceIds=[instance_id])
        logger.info("Rebooted AWS EC2 instance %s", instance_id)

    def terminate_instance(self, instance_id: str) -> None:
        from botocore.exceptions import ClientError

        try:
            self._client().terminate_instances(InstanceIds=[instance_id])
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code not in {"InvalidInstanceID.NotFound", "InvalidInstanceID.Malformed"}:
                raise GpuProviderError(f"AWS terminate_instances failed: {exc}") from exc
        logger.info("Terminated AWS EC2 instance %s", instance_id)

    def list_instances(self, *, tag: str = "kaithi-gpu-worker") -> list[ProviderInstance]:
        from botocore.exceptions import BotoCoreError, ClientError

        ec2 = self._client()
        try:
            response = ec2.describe_instances(
                Filters=[
                    {"Name": "tag:kaithi-gpu-worker", "Values": ["true"]},
                    {"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]},
                ]
            )
        except (ClientError, BotoCoreError) as exc:
            raise GpuProviderError(f"AWS describe_instances failed: {exc}") from exc

        instances: list[ProviderInstance] = []
        for reservation in response.get("Reservations", []):
            for inst in reservation.get("Instances", []):
                instance_id = inst.get("InstanceId", "")
                ec2_state = inst.get("State", {}).get("Name", "pending")
                state = _STATE_MAP.get(ec2_state, ProviderState.PROVISIONING)
                public_ip = inst.get("PublicIpAddress")
                if ec2_state == "running" and public_ip:
                    state = ProviderState.READY
                instances.append(
                    ProviderInstance(
                        instance_id=instance_id,
                        provider=self.provider_name,
                        region=inst.get("Placement", {}).get("AvailabilityZone", self.creds.region or ""),
                        instance_type=inst.get("InstanceType", ""),
                        state=state,
                        public_ip=public_ip,
                        private_ip=inst.get("PrivateIpAddress"),
                        raw={"ec2_state": ec2_state},
                    )
                )
        return instances

    def get_status(self, instance_id: str) -> ProviderInstance:
        from botocore.exceptions import ClientError

        ec2 = self._client()
        try:
            response = ec2.describe_instances(InstanceIds=[instance_id])
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "InvalidInstanceID.NotFound":
                return ProviderInstance(
                    instance_id=instance_id,
                    provider=self.provider_name,
                    region=self.creds.region or "",
                    instance_type="",
                    state=ProviderState.TERMINATED,
                )
            raise GpuProviderError(f"AWS describe_instances failed: {exc}") from exc

        reservations = response.get("Reservations", [])
        if not reservations or not reservations[0].get("Instances"):
            return ProviderInstance(
                instance_id=instance_id,
                provider=self.provider_name,
                region=self.creds.region or "",
                instance_type="",
                state=ProviderState.TERMINATED,
            )
        inst = reservations[0]["Instances"][0]
        ec2_state = inst.get("State", {}).get("Name", "pending")
        public_ip = inst.get("PublicIpAddress")
        state = _STATE_MAP.get(ec2_state, ProviderState.PROVISIONING)
        if ec2_state == "running" and public_ip and self._checks_passed(ec2, instance_id):
            state = ProviderState.READY
        return ProviderInstance(
            instance_id=instance_id,
            provider=self.provider_name,
            region=inst.get("Placement", {}).get("AvailabilityZone", self.creds.region or ""),
            instance_type=inst.get("InstanceType", ""),
            state=state,
            public_ip=public_ip,
            private_ip=inst.get("PrivateIpAddress"),
            raw={"ec2_state": ec2_state},
        )

    @staticmethod
    def _checks_passed(ec2, instance_id: str) -> bool:
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            resp = ec2.describe_instance_status(
                InstanceIds=[instance_id], IncludeAllInstances=True
            )
        except (ClientError, BotoCoreError):
            return False
        statuses = resp.get("InstanceStatuses", [])
        if not statuses:
            return False
        s = statuses[0]
        return (
            s.get("SystemStatus", {}).get("Status") == "ok"
            and s.get("InstanceStatus", {}).get("Status") == "ok"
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
            logger.warning("AWS hardware probe failed: %s", exc)
            return GpuHardware(gpu_model=str(instance.raw.get("gpu_name", "unknown")))

    def _ssh(self, instance: ProviderInstance, command: str, *, timeout: int = 60) -> str:
        return prov.run_ssh(
            host=instance.public_ip or "",
            username=self.creds.extra.get("ssh_username", "ubuntu"),
            command=command,
            private_key=self.creds.extra.get("ssh_private_key"),
            timeout=timeout,
        )
