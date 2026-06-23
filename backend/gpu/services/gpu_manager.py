"""DB-facing GPU lifecycle orchestration.

This is the only place that both talks to the database (``gpu_instances`` /
``gpu_usage_logs``) and drives provider drivers. The REST layer calls this; the
provider drivers know nothing about persistence.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.gpu.domain import GpuProviderError, ProviderState, SpawnRequest
from backend.gpu.domain import GpuPurpose as DomainPurpose
from backend.gpu.providers.base import GpuProvider
from backend.gpu.providers.factory import create_provider, supported_providers
from backend.models.cloud_provider import CloudProvider
from backend.models.gpu_catalog import GpuCatalog
from backend.models.gpu_instance import (
    TERMINAL_GPU_STATUSES,
    GpuInstanceRecord,
    GpuInstanceStatus,
    GpuPurpose,
)
from backend.models.gpu_usage_log import GpuUsageLog

logger = logging.getLogger(__name__)

# Provider-reported state -> persisted lifecycle status.
_STATE_TO_STATUS: dict[ProviderState, GpuInstanceStatus] = {
    ProviderState.PENDING: GpuInstanceStatus.PROVISIONING,
    ProviderState.PROVISIONING: GpuInstanceStatus.PROVISIONING,
    ProviderState.BOOTING: GpuInstanceStatus.BOOTING,
    ProviderState.RUNNING: GpuInstanceStatus.RUNNING,
    ProviderState.READY: GpuInstanceStatus.READY,
    ProviderState.STOPPING: GpuInstanceStatus.STOPPED,
    ProviderState.STOPPED: GpuInstanceStatus.STOPPED,
    ProviderState.TERMINATED: GpuInstanceStatus.TERMINATED,
    ProviderState.ERROR: GpuInstanceStatus.FAILED,
}


class GpuManagerError(RuntimeError):
    pass


class GpuNotFoundError(GpuManagerError):
    pass


class GpuManager:
    """Lifecycle façade: spawn / start / stop / restart / delete / list / get / metrics."""

    # --- Read --------------------------------------------------------------

    def list_instances(
        self, db: Session, *, include_terminated: bool = False
    ) -> list[dict[str, Any]]:
        query = select(GpuInstanceRecord).order_by(GpuInstanceRecord.created_at.desc())
        if not include_terminated:
            query = query.where(
                GpuInstanceRecord.status.notin_(list(TERMINAL_GPU_STATUSES))
            )
        return [self._to_dict(r) for r in db.scalars(query)]

    def get_instance(self, db: Session, instance_pk: str) -> dict[str, Any]:
        return self._to_dict(self._require(db, instance_pk))

    def get_record(self, db: Session, instance_pk: str) -> GpuInstanceRecord:
        return self._require(db, instance_pk)

    # --- Create ------------------------------------------------------------

    def spawn(
        self,
        db: Session,
        *,
        provider_name: str,
        catalog_id: Optional[str] = None,
        instance_type: Optional[str] = None,
        region: Optional[str] = None,
        gpu_type: Optional[str] = None,
        name: Optional[str] = None,
        purpose: GpuPurpose = GpuPurpose.TRAINING,
        hourly_cost: Optional[float] = None,
        created_by: Optional[str] = None,
    ) -> dict[str, Any]:
        """Create a standalone GPU pool entry and kick off async provisioning."""
        provider_name = provider_name.strip().lower()
        if provider_name not in supported_providers():
            raise GpuManagerError(
                f"Unsupported provider '{provider_name}'. "
                f"Supported: {', '.join(supported_providers())}."
            )

        provider_record = db.scalar(
            select(CloudProvider).where(CloudProvider.provider_name == provider_name)
        )

        catalog: Optional[GpuCatalog] = None
        if catalog_id:
            catalog = db.get(GpuCatalog, catalog_id)
            if catalog is None:
                raise GpuManagerError(f"GPU catalog entry '{catalog_id}' not found.")
            instance_type = instance_type or catalog.instance_type
            region = region or catalog.region
            gpu_type = gpu_type or catalog.gpu_name
            hourly_cost = hourly_cost if hourly_cost is not None else catalog.hourly_cost

        if not instance_type:
            raise GpuManagerError("instance_type (or catalog_id) is required.")

        record = GpuInstanceRecord(
            name=name,
            purpose=purpose,
            provider=provider_name,
            provider_id=provider_record.id if provider_record else None,
            catalog_id=catalog.id if catalog else None,
            instance_id="",  # populated once the provider returns a handle
            gpu_type=gpu_type or instance_type,
            region=region,
            hourly_cost=hourly_cost,
            status=GpuInstanceStatus.CREATING,
            created_by=created_by,
        )
        db.add(record)
        db.commit()
        db.refresh(record)

        self._dispatch_provision(record.id, instance_type=instance_type, region=region or "")
        return self._to_dict(record)

    def provision(self, db: Session, instance_pk: str, *, instance_type: str, region: str) -> None:
        """Heavy provisioning step — run in a worker, not in the request path."""
        record = self._require(db, instance_pk)
        try:
            provider = self._provider_for(db, record)
            request = SpawnRequest(
                instance_type=instance_type,
                region=region or (record.region or ""),
                gpu_name=record.gpu_type,
                purpose=DomainPurpose(record.purpose.value),
                name=record.name,
                ref=record.id,
            )
            instance = provider.create_instance(request)
            record.instance_id = instance.instance_id
            record.region = instance.region or record.region
            record.status = GpuInstanceStatus.PROVISIONING
            db.commit()

            instance = provider.wait_until_ready(instance)
            record.ip_address = instance.public_ip
            record.status = GpuInstanceStatus.BOOTING
            db.commit()

            hardware = provider.get_hardware(instance)
            record.gpu_details_json = json.dumps(hardware.to_dict())
            record.status = GpuInstanceStatus.READY
            record.error_message = None
            db.commit()
            logger.info("GPU instance %s provisioned and READY", record.id)
        except Exception as exc:  # noqa: BLE001 - record failure, don't crash worker
            logger.exception("Provisioning failed for GPU %s", instance_pk)
            record.status = GpuInstanceStatus.FAILED
            record.error_message = str(exc)[:1000]
            db.commit()

    # --- Power operations --------------------------------------------------

    def start(self, db: Session, instance_pk: str) -> dict[str, Any]:
        record = self._require(db, instance_pk)
        self._guard_has_instance(record)
        provider = self._provider_for(db, record)
        provider.start_instance(record.instance_id)
        record.status = GpuInstanceStatus.BOOTING
        record.error_message = None
        db.commit()
        return self.refresh_status(db, instance_pk)

    def stop(self, db: Session, instance_pk: str) -> dict[str, Any]:
        record = self._require(db, instance_pk)
        self._guard_has_instance(record)
        provider = self._provider_for(db, record)
        provider.stop_instance(record.instance_id)
        record.status = GpuInstanceStatus.STOPPED
        db.commit()
        return self._to_dict(record)

    def restart(self, db: Session, instance_pk: str) -> dict[str, Any]:
        record = self._require(db, instance_pk)
        self._guard_has_instance(record)
        provider = self._provider_for(db, record)
        provider.restart_instance(record.instance_id)
        record.status = GpuInstanceStatus.BOOTING
        record.error_message = None
        db.commit()
        return self.refresh_status(db, instance_pk)

    def delete(self, db: Session, instance_pk: str) -> dict[str, Any]:
        record = self._require(db, instance_pk)
        if record.instance_id:
            try:
                self._provider_for(db, record).terminate_instance(record.instance_id)
            except GpuProviderError as exc:
                logger.warning("Terminate call failed for %s: %s", instance_pk, exc)
        record.status = GpuInstanceStatus.TERMINATED
        record.terminated_at = datetime.now(timezone.utc)
        db.commit()
        return self._to_dict(record)

    # --- Status + metrics --------------------------------------------------

    def refresh_status(self, db: Session, instance_pk: str) -> dict[str, Any]:
        record = self._require(db, instance_pk)
        if not record.instance_id or record.status in TERMINAL_GPU_STATUSES:
            return self._to_dict(record)
        try:
            status = self._provider_for(db, record).get_status(record.instance_id)
        except GpuProviderError as exc:
            logger.warning("Status poll failed for %s: %s", instance_pk, exc)
            return self._to_dict(record)

        new_status = _STATE_TO_STATUS.get(status.state)
        # Don't clobber a RUNNING (workload-active) status with a plain READY poll.
        if new_status and not (
            record.status == GpuInstanceStatus.RUNNING and new_status == GpuInstanceStatus.READY
        ):
            record.status = new_status
        if status.public_ip:
            record.ip_address = status.public_ip
        db.commit()
        return self._to_dict(record)

    def get_metrics(self, db: Session, instance_pk: str, *, persist: bool = True) -> dict[str, Any]:
        record = self._require(db, instance_pk)
        if not record.instance_id:
            return {"available": False, "message": "Instance not provisioned yet."}
        provider = self._provider_for(db, record)
        try:
            status = provider.get_status(record.instance_id)
            if status.public_ip:
                record.ip_address = status.public_ip
                db.commit()
            metrics = provider.get_metrics(status)
        except GpuProviderError as exc:
            return {"available": False, "message": str(exc)}

        payload = metrics.to_dict()
        if persist and metrics.available:
            db.add(GpuUsageLog(gpu_instance_id=record.id, metrics_json=json.dumps(payload)))
            db.commit()
        return payload

    # --- Internal helpers --------------------------------------------------

    def _provider_for(self, db: Session, record: GpuInstanceRecord) -> GpuProvider:
        provider_record = None
        if record.provider_id:
            provider_record = db.get(CloudProvider, record.provider_id)
        if provider_record is None:
            provider_record = db.scalar(
                select(CloudProvider).where(CloudProvider.provider_name == record.provider)
            )
        return create_provider(record.provider, cloud_provider_record=provider_record)

    def _require(self, db: Session, instance_pk: str) -> GpuInstanceRecord:
        record = db.get(GpuInstanceRecord, instance_pk)
        if record is None:
            raise GpuNotFoundError(f"GPU instance '{instance_pk}' not found.")
        return record

    @staticmethod
    def _guard_has_instance(record: GpuInstanceRecord) -> None:
        if not record.instance_id:
            raise GpuManagerError(
                "GPU is still provisioning (no provider instance id yet)."
            )
        if record.status in TERMINAL_GPU_STATUSES:
            raise GpuManagerError(
                f"GPU is in terminal state {record.status.value}; operation not allowed."
            )

    @staticmethod
    def _dispatch_provision(instance_pk: str, *, instance_type: str, region: str) -> None:
        """Enqueue provisioning on Celery; fall back to a background thread."""
        try:
            from backend.workers.gpu_lifecycle_tasks import provision_gpu_instance

            provision_gpu_instance.delay(instance_pk, instance_type, region)
            return
        except Exception as exc:  # noqa: BLE001 - broker unavailable, degrade gracefully
            logger.warning("Celery dispatch failed (%s); provisioning in a thread.", exc)

        import threading

        from backend.models.database import SessionLocal

        def _run() -> None:
            session = SessionLocal()
            try:
                GpuManager().provision(
                    session, instance_pk, instance_type=instance_type, region=region
                )
            finally:
                session.close()

        threading.Thread(target=_run, daemon=True).start()

    @staticmethod
    def _to_dict(record: GpuInstanceRecord) -> dict[str, Any]:
        gpu_details: dict = {}
        if record.gpu_details_json:
            try:
                gpu_details = json.loads(record.gpu_details_json)
            except json.JSONDecodeError:
                gpu_details = {}
        return {
            "id": record.id,
            "name": record.name,
            "purpose": record.purpose.value if record.purpose else None,
            "provider": record.provider,
            "provider_id": record.provider_id,
            "catalog_id": record.catalog_id,
            "instance_id": record.instance_id,
            "gpu_type": record.gpu_type,
            "ip_address": record.ip_address,
            "region": record.region,
            "hourly_cost": record.hourly_cost,
            "status": record.status.value,
            "gpu_details": gpu_details,
            "training_job_id": record.training_job_id,
            "created_by": record.created_by,
            "error_message": record.error_message,
            "created_at": record.created_at.isoformat() if record.created_at else None,
            "updated_at": record.updated_at.isoformat() if record.updated_at else None,
            "terminated_at": record.terminated_at.isoformat() if record.terminated_at else None,
        }
