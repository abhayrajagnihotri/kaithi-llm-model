"""GPU service abstraction — connect, probe, and orchestrate training on GPU servers."""

from __future__ import annotations

import json
import logging
import subprocess
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.models.gpu_configuration import GpuConfiguration, GpuConnectionStatus
from backend.models.training_job import TrainingJob
from backend.services.credential_encryption import decrypt_secret, encrypt_secret
from backend.services.gpu_environment import detect_gpu_extended
from backend.services.model_server import get_model_server
from backend.services.training_job_service import TrainingJobError, TrainingJobService

logger = logging.getLogger(__name__)


@dataclass
class GpuStatusResult:
    available: bool
    connected: bool
    cuda_version: str | None
    driver_version: str | None
    gpu_type: str | None
    memory_capacity_gb: float | None
    available_vram_gb: float | None
    gpu_utilization_pct: float | None
    device_count: int
    simulation_mode: bool
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class GpuServiceError(Exception):
    """Raised when GPU operations fail."""


class GpuService:
    def get_active_config(self, db: Session) -> GpuConfiguration | None:
        return db.scalar(
            select(GpuConfiguration)
            .where(GpuConfiguration.is_active.is_(True))
            .order_by(GpuConfiguration.is_default.desc(), GpuConfiguration.updated_at.desc())
        )

    def list_configs(self, db: Session) -> list[GpuConfiguration]:
        return list(
            db.scalars(
                select(GpuConfiguration).order_by(
                    GpuConfiguration.is_default.desc(), GpuConfiguration.name
                )
            )
        )

    def upsert_config(
        self,
        db: Session,
        *,
        config_id: str | None,
        name: str,
        provider: str,
        host: str,
        port: int = 22,
        ssh_username: str | None = None,
        ssh_password: str | None = None,
        ssh_private_key: str | None = None,
        api_token: str | None = None,
        gpu_type: str | None = None,
        cuda_version: str | None = None,
        memory_capacity_gb: float | None = None,
        is_default: bool = False,
    ) -> GpuConfiguration:
        if is_default:
            db.execute(update(GpuConfiguration).values(is_default=False))

        if config_id:
            config = db.get(GpuConfiguration, config_id)
            if config is None:
                raise GpuServiceError("GPU configuration not found.")
        else:
            config = GpuConfiguration(name=name.strip(), provider=provider.strip(), host=host.strip())
            db.add(config)

        config.name = name.strip()
        config.provider = provider.strip().lower()
        config.host = host.strip()
        config.port = port
        config.ssh_username = ssh_username
        config.gpu_type = gpu_type
        config.cuda_version = cuda_version
        config.memory_capacity_gb = memory_capacity_gb
        config.is_default = is_default
        config.is_active = True

        if ssh_password is not None:
            config.ssh_password_encrypted = encrypt_secret(ssh_password)
        if ssh_private_key is not None:
            config.ssh_private_key_encrypted = encrypt_secret(ssh_private_key)
        if api_token is not None:
            config.api_token_encrypted = encrypt_secret(api_token)

        db.commit()
        db.refresh(config)
        return config

    def connect_gpu(self, db: Session, config_id: str | None = None) -> GpuStatusResult:
        """Validate GPU connection and update stored status."""
        config = self._resolve_config(db, config_id)
        status = self.check_gpu_status(config)
        config.connection_status = (
            GpuConnectionStatus.CONNECTED if status.connected else GpuConnectionStatus.ERROR
        )
        config.last_validated_at = datetime.now(timezone.utc)
        config.last_error = None if status.connected else status.message
        config.cuda_version = status.cuda_version
        config.driver_version = status.driver_version
        config.gpu_type = status.gpu_type or config.gpu_type
        config.memory_capacity_gb = status.memory_capacity_gb
        config.available_vram_gb = status.available_vram_gb
        config.gpu_utilization_pct = status.gpu_utilization_pct
        db.commit()
        return status

    def check_gpu_status(self, config: GpuConfiguration | None = None) -> GpuStatusResult:
        if config is None or config.provider == "local" or config.host in {"localhost", "127.0.0.1"}:
            return self._local_gpu_status()

        try:
            output = self._run_remote_nvidia_smi(config)
            return self._parse_nvidia_smi(output)
        except Exception as exc:
            logger.warning("Remote GPU check failed for %s: %s", config.host, exc)
            return GpuStatusResult(
                available=False,
                connected=False,
                cuda_version=None,
                driver_version=None,
                gpu_type=None,
                memory_capacity_gb=None,
                available_vram_gb=None,
                gpu_utilization_pct=None,
                device_count=0,
                simulation_mode=False,
                message=str(exc),
            )

    def get_gpu_details(self, db: Session, config_id: str | None = None) -> dict[str, Any]:
        config = self._resolve_config(db, config_id)
        live = self.check_gpu_status(config)
        return {
            "config": self._config_to_dict(config),
            "live_status": live.to_dict(),
        }

    def start_training(
        self,
        db: Session,
        *,
        model_name: str,
        dataset_version: str | None = None,
        dataset_version_id: str | None = None,
        training_config: dict[str, Any] | None = None,
        created_by: str | None = None,
        gpu_config_id: str | None = None,
        cloud_provider_id: str | None = None,
        gpu_catalog_id: str | None = None,
    ) -> TrainingJob:
        config = self._resolve_config(db, gpu_config_id) if gpu_config_id else self.get_active_config(db)
        if config and not cloud_provider_id:
            status = self.connect_gpu(db, config.id)
            if not status.available and not status.simulation_mode:
                raise GpuServiceError(f"GPU unavailable: {status.message}")

        job_service = TrainingJobService()
        try:
            job = job_service.start_training(
                db,
                model_name=model_name,
                dataset_version=dataset_version,
                dataset_version_id=dataset_version_id,
                training_config=training_config,
                created_by=created_by,
                dispatch=True,
                cloud_provider_id=cloud_provider_id,
                gpu_catalog_id=gpu_catalog_id,
            )
        except TrainingJobError as exc:
            raise GpuServiceError(str(exc)) from exc

        if config:
            job.gpu_config_id = config.id
            db.commit()
            db.refresh(job)
        return job

    def stop_training(self, db: Session, job_id: str) -> TrainingJob:
        job_service = TrainingJobService()
        try:
            return job_service.cancel_job(db, job_id)
        except TrainingJobError as exc:
            raise GpuServiceError(str(exc)) from exc

    def pause_training(self, db: Session, job_id: str) -> TrainingJob:
        job_service = TrainingJobService()
        try:
            return job_service.pause_job(db, job_id)
        except TrainingJobError as exc:
            raise GpuServiceError(str(exc)) from exc

    def resume_training(self, db: Session, job_id: str) -> TrainingJob:
        job_service = TrainingJobService()
        try:
            return job_service.resume_job(db, job_id)
        except TrainingJobError as exc:
            raise GpuServiceError(str(exc)) from exc

    def restart_model_server(self, db: Session) -> dict[str, Any]:
        from backend.services.model_lifecycle_service import ModelLifecycleService

        active = ModelLifecycleService().get_active_model(db)
        if active is None:
            raise GpuServiceError("No deployed model to reload.")

        server = get_model_server()
        success = server.reload_model(
            model_path=active.path,
            model_name=active.model_name,
            version=active.version,
            accuracy=active.accuracy,
            created_at=active.created_at,
            registry_id=active.id,
        )
        if not success:
            raise GpuServiceError("Model server reload failed.")
        return {
            "success": True,
            "model_name": active.model_name,
            "version": active.version,
            "message": "Model server restarted with deployed checkpoint.",
        }

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _local_gpu_status() -> GpuStatusResult:
        info = detect_gpu_extended()
        return GpuStatusResult(
            available=info.available,
            connected=info.available or info.simulation_mode,
            cuda_version=info.cuda_version,
            driver_version=info.driver_version,
            gpu_type=info.device_name,
            memory_capacity_gb=info.total_memory_gb,
            available_vram_gb=info.free_memory_gb,
            gpu_utilization_pct=info.utilization_pct,
            device_count=info.device_count,
            simulation_mode=info.simulation_mode,
            message="Local GPU detected." if info.available else info.message,
        )

    @staticmethod
    def _run_remote_nvidia_smi(config: GpuConfiguration) -> str:
        query = (
            "nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free,"
            "utilization.gpu --format=csv,noheader,nounits"
        )
        ssh_cmd = ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=15", "-p", str(config.port)]

        private_key = decrypt_secret(config.ssh_private_key_encrypted)
        password = decrypt_secret(config.ssh_password_encrypted)
        key_file: tempfile._TemporaryFileWrapper[bytes] | None = None

        try:
            if private_key:
                key_file = tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".pem")
                key_file.write(private_key)
                key_file.flush()
                key_file.close()
                ssh_cmd.extend(["-i", key_file.name])

            target = f"{config.ssh_username}@{config.host}" if config.ssh_username else config.host
            ssh_cmd.extend([target, query])

            env = None
            if password and not private_key:
                ssh_cmd = [
                    "sshpass",
                    "-p",
                    password,
                    *ssh_cmd,
                ]

            result = subprocess.run(
                ssh_cmd,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if result.returncode != 0:
                raise GpuServiceError(result.stderr.strip() or "SSH nvidia-smi failed.")
            return result.stdout.strip()
        finally:
            if key_file is not None:
                import os

                try:
                    os.unlink(key_file.name)
                except OSError:
                    pass

    @staticmethod
    def _parse_nvidia_smi(output: str) -> GpuStatusResult:
        line = output.splitlines()[0] if output else ""
        parts = [part.strip() for part in line.split(",")]
        if len(parts) < 5:
            raise GpuServiceError(f"Unexpected nvidia-smi output: {output!r}")

        name, driver, total_mb, free_mb, util = parts[:5]
        total_gb = round(float(total_mb) / 1024, 2)
        free_gb = round(float(free_mb) / 1024, 2)
        util_pct = float(util)

        return GpuStatusResult(
            available=True,
            connected=True,
            cuda_version=None,
            driver_version=driver,
            gpu_type=name,
            memory_capacity_gb=total_gb,
            available_vram_gb=free_gb,
            gpu_utilization_pct=util_pct,
            device_count=1,
            simulation_mode=False,
            message="Remote GPU connected.",
        )

    def _resolve_config(self, db: Session, config_id: str | None) -> GpuConfiguration:
        if config_id:
            config = db.get(GpuConfiguration, config_id)
            if config is None:
                raise GpuServiceError("GPU configuration not found.")
            return config
        config = self.get_active_config(db)
        if config is None:
            raise GpuServiceError("No GPU configuration found. Add one from the admin dashboard.")
        return config

    @staticmethod
    def _config_to_dict(config: GpuConfiguration) -> dict[str, Any]:
        return {
            "id": config.id,
            "name": config.name,
            "provider": config.provider,
            "host": config.host,
            "port": config.port,
            "ssh_username": config.ssh_username,
            "has_ssh_password": bool(config.ssh_password_encrypted),
            "has_ssh_private_key": bool(config.ssh_private_key_encrypted),
            "has_api_token": bool(config.api_token_encrypted),
            "gpu_type": config.gpu_type,
            "cuda_version": config.cuda_version,
            "driver_version": config.driver_version,
            "memory_capacity_gb": config.memory_capacity_gb,
            "available_vram_gb": config.available_vram_gb,
            "gpu_utilization_pct": config.gpu_utilization_pct,
            "is_active": config.is_active,
            "is_default": config.is_default,
            "connection_status": config.connection_status.value,
            "last_validated_at": config.last_validated_at.isoformat()
            if config.last_validated_at
            else None,
            "last_error": config.last_error,
            "created_at": config.created_at.isoformat(),
            "updated_at": config.updated_at.isoformat(),
        }
