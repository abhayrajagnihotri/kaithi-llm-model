"""Post-provision GPU bootstrap — SSH-based environment preparation."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Callable

from sqlalchemy.orm import Session

from backend.config.settings import get_settings
from backend.gpu.domain import GpuProviderError
from backend.gpu.providers.factory import create_provider
from backend.gpu.services import provisioning_service as prov
from backend.gpu.services.worker_env import build_training_worker_env
from backend.models.cloud_provider import CloudProvider
from backend.models.gpu_instance import (
    GpuBootstrapStatus,
    GpuInstanceRecord,
    GpuInstanceStatus,
)
from backend.gpu.providers.base import GpuProvider
from sqlalchemy import select

logger = logging.getLogger(__name__)

BOOTSTRAP_LOG_LIMIT = 120_000
SSH_CONNECT_ATTEMPTS = 12
SSH_CONNECT_DELAY_SECONDS = 15
TRANSIENT_RETRY_LIMIT = 3

_PROGRESS_BY_STATUS: dict[GpuBootstrapStatus, int] = {
    GpuBootstrapStatus.CREATED: 5,
    GpuBootstrapStatus.BOOTSTRAPPING: 20,
    GpuBootstrapStatus.INSTALLING_DRIVER: 45,
    GpuBootstrapStatus.INSTALLING_DOCKER: 65,
    GpuBootstrapStatus.VERIFYING_GPU: 85,
    GpuBootstrapStatus.READY: 100,
    GpuBootstrapStatus.FAILED: 0,
}


class BootstrapError(RuntimeError):
    """Base bootstrap failure."""


class BootstrapTransientError(BootstrapError):
    """Retryable bootstrap failure (SSH unreachable, transient network)."""


class BootstrapPermanentError(BootstrapError):
    """Non-retryable bootstrap failure."""


class GpuBootstrapService:
    """Prepare a freshly provisioned GPU VM for training workloads."""

    def run(self, db: Session, instance_pk: str) -> None:
        record = db.get(GpuInstanceRecord, instance_pk)
        if record is None:
            raise BootstrapPermanentError(f"GPU instance '{instance_pk}' not found.")
        if not record.ip_address or not record.instance_id:
            raise BootstrapPermanentError("GPU instance has no IP or provider instance id yet.")

        provider = self._provider_for(db, record)
        ssh = self._ssh_runner(provider, record.ip_address)

        try:
            self._set_status(
                db,
                record,
                status=GpuBootstrapStatus.CREATED,
                step="Bootstrap job created",
            )
            self._run_step(
                db,
                record,
                status=GpuBootstrapStatus.BOOTSTRAPPING,
                step="Connecting via SSH",
                action=lambda: self._wait_for_ssh(ssh),
            )
            self._run_step(
                db,
                record,
                status=GpuBootstrapStatus.BOOTSTRAPPING,
                step="Verifying OS availability",
                action=lambda: ssh("uname -a && test -f /etc/os-release"),
            )
            self._run_step(
                db,
                record,
                status=GpuBootstrapStatus.BOOTSTRAPPING,
                step="Waiting for cloud-init",
                action=lambda: ssh(
                    "if command -v cloud-init >/dev/null 2>&1; then "
                    "cloud-init status --wait || true; fi",
                    timeout=600,
                ),
            )
            self._run_step(
                db,
                record,
                status=GpuBootstrapStatus.BOOTSTRAPPING,
                step="Installing base packages",
                action=lambda: ssh(
                    "export DEBIAN_FRONTEND=noninteractive && "
                    "apt-get update -y && "
                    "apt-get install -y curl ca-certificates gnupg lsb-release apt-transport-https",
                    timeout=600,
                ),
            )
            self._run_step(
                db,
                record,
                status=GpuBootstrapStatus.INSTALLING_DRIVER,
                step="Installing/verifying NVIDIA drivers",
                action=lambda: self._ensure_nvidia_driver(ssh),
            )
            self._run_step(
                db,
                record,
                status=GpuBootstrapStatus.INSTALLING_DOCKER,
                step="Installing Docker",
                action=lambda: ssh(
                    "if ! command -v docker >/dev/null 2>&1; then "
                    "curl -fsSL https://get.docker.com | sh; fi && "
                    "systemctl enable docker && systemctl start docker",
                    timeout=600,
                ),
            )
            self._run_step(
                db,
                record,
                status=GpuBootstrapStatus.INSTALLING_DOCKER,
                step="Installing NVIDIA Container Toolkit",
                action=lambda: self._install_nvidia_toolkit(ssh),
            )
            hardware_output = self._run_step(
                db,
                record,
                status=GpuBootstrapStatus.VERIFYING_GPU,
                step="Verifying GPU with nvidia-smi",
                action=lambda: ssh("nvidia-smi"),
                capture=True,
            )
            self._run_step(
                db,
                record,
                status=GpuBootstrapStatus.VERIFYING_GPU,
                step="Deploying training worker container",
                action=lambda: self._deploy_worker(ssh, record, provider),
                timeout=900,
            )
            self._run_step(
                db,
                record,
                status=GpuBootstrapStatus.VERIFYING_GPU,
                step="Verifying worker container",
                action=lambda: self._verify_worker(ssh),
            )

            hardware = prov.parse_hardware(
                hardware_output or "",
                fallback_model=record.gpu_type,
            )
            record.gpu_details_json = json.dumps(hardware.to_dict())
            record.bootstrap_status = GpuBootstrapStatus.READY
            record.bootstrap_step = "Ready for training"
            record.status = GpuInstanceStatus.READY
            record.gpu_ready_at = datetime.now(timezone.utc)
            record.last_idle_at = datetime.now(timezone.utc)
            record.failure_reason = None
            record.error_message = None
            db.commit()
            self._log_event(record.id, step="complete", status="success")
            logger.info("GPU %s bootstrap complete — READY_FOR_TRAINING", record.id)
        except BootstrapTransientError as exc:
            self._mark_failed(db, record, str(exc), permanent=False)
            raise
        except BootstrapPermanentError as exc:
            self._mark_failed(db, record, str(exc), permanent=True)
            raise
        except GpuProviderError as exc:
            message = str(exc)
            if self._is_transient(message):
                self._mark_failed(db, record, message, permanent=False)
                raise BootstrapTransientError(message) from exc
            self._mark_failed(db, record, message, permanent=True)
            raise BootstrapPermanentError(message) from exc
        except Exception as exc:  # noqa: BLE001
            message = str(exc)
            logger.exception("Bootstrap failed for GPU %s", instance_pk)
            self._mark_failed(db, record, message, permanent=True)
            raise BootstrapPermanentError(message) from exc

    def health_check(self, db: Session, instance_pk: str) -> dict[str, Any]:
        record = db.get(GpuInstanceRecord, instance_pk)
        if record is None:
            raise BootstrapPermanentError(f"GPU instance '{instance_pk}' not found.")

        now = datetime.now(timezone.utc)
        record.last_health_check = now
        db.commit()

        if record.bootstrap_status != GpuBootstrapStatus.READY:
            return {
                "status": "bootstrapping" if record.status != GpuInstanceStatus.FAILED else "unhealthy",
                "gpu": record.gpu_type,
                "cuda": False,
                "docker": False,
                "worker": False,
                "ssh": False,
                "bootstrap_status": record.bootstrap_status.value if record.bootstrap_status else None,
                "bootstrap_step": record.bootstrap_step,
                "bootstrap_progress": bootstrap_progress(record),
                "checked_at": now.isoformat(),
            }

        if not record.ip_address:
            return {
                "status": "unknown",
                "gpu": record.gpu_type,
                "cuda": False,
                "docker": False,
                "worker": False,
                "ssh": False,
                "message": "No IP address on record.",
                "checked_at": now.isoformat(),
            }

        provider = self._provider_for(db, record)
        ssh = self._ssh_runner(provider, record.ip_address)
        checks = {
            "ssh": False,
            "cuda": False,
            "docker": False,
            "worker": False,
            "gpu": record.gpu_type,
        }
        try:
            ssh("echo ok", timeout=30)
            checks["ssh"] = True
            nvidia_out = ssh("nvidia-smi --query-gpu=name --format=csv,noheader", timeout=30)
            checks["cuda"] = bool(nvidia_out.strip())
            if nvidia_out.strip():
                checks["gpu"] = nvidia_out.strip().splitlines()[0]
            docker_out = ssh("systemctl is-active docker", timeout=30)
            checks["docker"] = docker_out.strip() == "active"
            worker_out = ssh(
                "docker ps --filter name=kaithi-training-worker --format '{{.Status}}'",
                timeout=30,
            )
            checks["worker"] = "Up" in (worker_out or "")
        except GpuProviderError as exc:
            return {
                "status": "unhealthy",
                **checks,
                "message": str(exc),
                "checked_at": now.isoformat(),
            }

        healthy = all(checks[k] for k in ("ssh", "cuda", "docker", "worker"))
        return {
            "status": "healthy" if healthy else "unhealthy",
            **checks,
            "checked_at": now.isoformat(),
        }

    def get_logs(self, record: GpuInstanceRecord) -> list[dict[str, Any]]:
        if not record.bootstrap_logs:
            return []
        entries: list[dict[str, Any]] = []
        for line in record.bootstrap_logs.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                entries.append({"message": line})
        return entries

    # --- Internal helpers ------------------------------------------------

    def _wait_for_ssh(self, ssh: Callable[..., str]) -> None:
        last_error = "SSH unreachable"
        for attempt in range(1, SSH_CONNECT_ATTEMPTS + 1):
            try:
                ssh("echo kaithi-bootstrap-ready", timeout=30)
                return
            except GpuProviderError as exc:
                last_error = str(exc)
                if attempt < SSH_CONNECT_ATTEMPTS:
                    time.sleep(SSH_CONNECT_DELAY_SECONDS)
        raise BootstrapTransientError(last_error)

    @staticmethod
    def _ensure_nvidia_driver(ssh: Callable[..., str]) -> None:
        try:
            ssh("nvidia-smi", timeout=60)
            return
        except GpuProviderError:
            pass
        ssh(
            "export DEBIAN_FRONTEND=noninteractive && "
            "apt-get update -y && "
            "apt-get install -y ubuntu-drivers-common && "
            "ubuntu-drivers install --gpgpu -y || "
            "apt-get install -y nvidia-driver-535 || apt-get install -y nvidia-driver-550",
            timeout=900,
        )
        ssh("nvidia-smi", timeout=60)

    @staticmethod
    def _install_nvidia_toolkit(ssh: Callable[..., str]) -> None:
        ssh(
            "if dpkg -s nvidia-container-toolkit >/dev/null 2>&1; then exit 0; fi && "
            "distribution=$(. /etc/os-release; echo ${ID}${VERSION_ID}) && "
            "curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | "
            "gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg && "
            "curl -s -L https://nvidia.github.io/libnvidia-container/${distribution}/libnvidia-container.list | "
            "sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | "
            "tee /etc/apt/sources.list.d/nvidia-container-toolkit.list && "
            "apt-get update -y && apt-get install -y nvidia-container-toolkit && "
            "nvidia-ctk runtime configure --runtime=docker && systemctl restart docker",
            timeout=600,
        )

    def _deploy_worker(
        self,
        ssh: Callable[..., str],
        record: GpuInstanceRecord,
        provider: GpuProvider,
    ) -> None:
        settings = get_settings()
        worker_image = (
            provider.creds.extra.get("worker_image")
            or settings.gpu_worker_docker_image
            or "kaithi-training-worker:latest"
        )
        env = build_training_worker_env(
            purpose=record.purpose.value if record.purpose else "TRAINING",
            provider=record.provider,
        )
        docker_env = " ".join(f"-e {k}={prov._sh_quote(v)}" for k, v in env.items())
        ssh(f"docker pull {worker_image}", timeout=900)
        ssh(
            "docker rm -f kaithi-training-worker 2>/dev/null || true && "
            f"docker run -d --restart unless-stopped --gpus all "
            f"--name kaithi-training-worker -p {prov.WORKER_PORT}:8080 "
            f"{docker_env} {worker_image} && "
            f"touch {prov.WORKER_READY_MARKER}",
            timeout=300,
        )

    @staticmethod
    def _verify_worker(ssh: Callable[..., str]) -> None:
        ssh(
            "docker ps --filter name=kaithi-training-worker --format '{{.Names}}' | "
            "grep -q kaithi-training-worker",
            timeout=60,
        )
        ssh(f"test -f {prov.WORKER_READY_MARKER} || docker ps | grep -q kaithi-training-worker")

    def _run_step(
        self,
        db: Session,
        record: GpuInstanceRecord,
        *,
        status: GpuBootstrapStatus,
        step: str,
        action: Callable[[], Any],
        capture: bool = False,
        timeout: int | None = None,
    ) -> Any:
        self._set_status(db, record, status=status, step=step)
        self._log_event(record.id, step=step, status="started")
        try:
            result = action()
            self._append_log(record, step=step, level="info", message="Step completed")
            db.commit()
            self._log_event(record.id, step=step, status="success")
            return result
        except Exception as exc:
            self._append_log(record, step=step, level="error", message=str(exc))
            db.commit()
            self._log_event(record.id, step=step, status="failed", error=str(exc))
            if self._is_transient(str(exc)):
                raise BootstrapTransientError(str(exc)) from exc
            raise BootstrapPermanentError(str(exc)) from exc

    def _set_status(
        self,
        db: Session,
        record: GpuInstanceRecord,
        *,
        status: GpuBootstrapStatus,
        step: str,
    ) -> None:
        record.bootstrap_status = status
        record.bootstrap_step = step
        record.status = GpuInstanceStatus.BOOTING
        self._append_log(record, step=step, level="info", message=f"Status -> {status.value}")
        db.commit()

    def _append_log(
        self,
        record: GpuInstanceRecord,
        *,
        step: str,
        level: str,
        message: str,
    ) -> None:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "step": step,
            "level": level,
            "message": message,
        }
        line = json.dumps(entry, ensure_ascii=True)
        existing = record.bootstrap_logs or ""
        combined = f"{existing}\n{line}".strip()
        if len(combined) > BOOTSTRAP_LOG_LIMIT:
            combined = combined[-BOOTSTRAP_LOG_LIMIT:]
        record.bootstrap_logs = combined

    def _mark_failed(
        self,
        db: Session,
        record: GpuInstanceRecord,
        message: str,
        *,
        permanent: bool,
    ) -> None:
        record.bootstrap_status = GpuBootstrapStatus.FAILED
        record.bootstrap_step = "Bootstrap failed"
        record.failure_reason = message[:2000]
        record.error_message = message[:1000]
        if permanent:
            record.status = GpuInstanceStatus.FAILED
        else:
            record.status = GpuInstanceStatus.BOOTING
        self._append_log(record, step="bootstrap", level="error", message=message)
        db.commit()
        self._log_event(record.id, step="bootstrap", status="failed", error=message)

    @staticmethod
    def _log_event(instance_id: str, *, step: str, status: str, error: str | None = None) -> None:
        payload: dict[str, Any] = {
            "event": "gpu_bootstrap",
            "instance_id": instance_id,
            "step": step,
            "status": status,
        }
        if error:
            payload["error"] = error[:500]
        logger.info(json.dumps(payload))

    @staticmethod
    def _is_transient(message: str) -> bool:
        lowered = message.lower()
        transient_markers = (
            "timed out",
            "timeout",
            "connection refused",
            "connection reset",
            "temporarily unavailable",
            "no route to host",
            "network is unreachable",
            "ssh command failed (exit 255)",
        )
        return any(marker in lowered for marker in transient_markers)

    @staticmethod
    def _ssh_runner(provider: GpuProvider, host: str) -> Callable[..., str]:
        username = provider.creds.extra.get("ssh_username", "root")
        private_key = provider.creds.extra.get("ssh_private_key")

        def _run(command: str, *, timeout: int = 120) -> str:
            return prov.run_ssh(
                host=host,
                username=username,
                command=command,
                private_key=private_key,
                timeout=timeout,
            )

        return _run

    @staticmethod
    def _provider_for(db: Session, record: GpuInstanceRecord) -> GpuProvider:
        provider_record = None
        if record.provider_id:
            provider_record = db.get(CloudProvider, record.provider_id)
        if provider_record is None:
            provider_record = db.scalar(
                select(CloudProvider).where(CloudProvider.provider_name == record.provider)
            )
        return create_provider(record.provider, cloud_provider_record=provider_record)


def bootstrap_progress(record: GpuInstanceRecord) -> int:
    if record.bootstrap_status is None:
        if record.status == GpuInstanceStatus.READY:
            return 100
        if record.status in {GpuInstanceStatus.PROVISIONING, GpuInstanceStatus.CREATING}:
            return 10
        if record.status == GpuInstanceStatus.BOOTING:
            return 30
        return 0
    return _PROGRESS_BY_STATUS.get(record.bootstrap_status, 0)
