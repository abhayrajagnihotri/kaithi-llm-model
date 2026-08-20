"""DB-facing GPU lifecycle orchestration.

This is the only place that both talks to the database (``gpu_instances`` /
``gpu_usage_logs``) and drives provider drivers. The REST layer calls this; the
provider drivers know nothing about persistence.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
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
    LIST_HIDDEN_GPU_STATUSES,
    TERMINAL_GPU_STATUSES,
    GpuBootstrapStatus,
    GpuInstanceRecord,
    GpuInstanceStatus,
    GpuPurpose,
)
from backend.gpu.services.bootstrap_service import GpuBootstrapService, bootstrap_progress
from backend.gpu.services.lifecycle_ops import GpuHealthMonitorService
from backend.gpu.services.retry_policy import exponential_backoff_delay, is_transient_cloud_error
from backend.gpu.services.sync_service import GpuSyncService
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
                GpuInstanceRecord.status.notin_(list(LIST_HIDDEN_GPU_STATUSES))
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
            spawn_extra: dict[str, Any] = {}
            if record.catalog_id:
                catalog = db.get(GpuCatalog, record.catalog_id)
                if catalog is not None:
                    spawn_extra["category"] = catalog.category
                    spawn_extra["free_tier_eligible"] = catalog.free_tier_eligible
                    if catalog.external_sku_id:
                        spawn_extra["external_sku_id"] = catalog.external_sku_id
                    if catalog.metadata_json:
                        try:
                            metadata = json.loads(catalog.metadata_json)
                            if isinstance(metadata, dict):
                                spawn_extra.update(metadata)
                        except json.JSONDecodeError:
                            pass
            request = SpawnRequest(
                instance_type=instance_type,
                region=region or (record.region or ""),
                gpu_name=record.gpu_type,
                purpose=DomainPurpose(record.purpose.value),
                name=record.name,
                ref=record.id,
                extra=spawn_extra,
            )
            instance = provider.create_instance(request)
            record.instance_id = instance.instance_id
            record.region = instance.region or record.region
            record.status = GpuInstanceStatus.PROVISIONING
            db.commit()

            instance = provider.wait_until_ready(instance)
            record.ip_address = instance.public_ip
            record.status = GpuInstanceStatus.BOOTING
            record.bootstrap_status = GpuBootstrapStatus.CREATED
            record.bootstrap_step = "Cloud instance ready — starting bootstrap"
            record.failure_reason = None
            db.commit()

            self._dispatch_bootstrap(record.id)
            logger.info("GPU instance %s provisioned — bootstrap queued", record.id)
        except Exception as exc:  # noqa: BLE001 - record failure, don't crash worker
            logger.exception("Provisioning failed for GPU %s", instance_pk)
            record.status = GpuInstanceStatus.FAILED
            record.bootstrap_status = GpuBootstrapStatus.FAILED
            record.error_message = str(exc)[:1000]
            record.failure_reason = str(exc)[:2000]
            record.last_error = str(exc)[:2000]
            if is_transient_cloud_error(str(exc)):
                record.next_retry_at = datetime.now(timezone.utc) + timedelta(
                    seconds=exponential_backoff_delay(record.retry_count)
                )
                db.commit()
                raise
            db.commit()

    def bootstrap(self, db: Session, instance_pk: str) -> None:
        """Run post-provision environment bootstrap on the GPU VM."""
        GpuBootstrapService().run(db, instance_pk)

    def retry_bootstrap(self, db: Session, instance_pk: str) -> dict[str, Any]:
        record = self._require(db, instance_pk)
        if not record.instance_id or not record.ip_address:
            raise GpuManagerError("GPU must be provisioned before bootstrap can run.")
        if record.status == GpuInstanceStatus.TERMINATED:
            raise GpuManagerError("Cannot bootstrap a terminated GPU.")

        record.status = GpuInstanceStatus.BOOTING
        record.bootstrap_status = GpuBootstrapStatus.CREATED
        record.bootstrap_step = "Bootstrap retry queued"
        record.failure_reason = None
        record.error_message = None
        db.commit()
        self._dispatch_bootstrap(record.id)
        return self._to_dict(record)

    def get_health(self, db: Session, instance_pk: str) -> dict[str, Any]:
        return GpuHealthMonitorService().check_instance(db, instance_pk)

    def sync_instance(self, db: Session, instance_pk: str) -> dict[str, Any]:
        self._require(db, instance_pk)
        return GpuSyncService().sync_instance(db, instance_pk)

    def record_operation_failure(
        self,
        db: Session,
        instance_pk: str,
        error: str,
        *,
        retry_index: int,
    ) -> None:
        record = self._require(db, instance_pk)
        record.retry_count = retry_index
        record.last_error = error[:2000]
        record.next_retry_at = datetime.now(timezone.utc) + timedelta(
            seconds=exponential_backoff_delay(retry_index)
        )
        db.commit()

    def get_bootstrap_logs(self, db: Session, instance_pk: str) -> list[dict[str, Any]]:
        record = self._require(db, instance_pk)
        return GpuBootstrapService().get_logs(record)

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

    def delete(
        self,
        db: Session,
        instance_pk: str,
        *,
        destroy_reason: str | None = None,
    ) -> dict[str, Any]:
        record = self._require(db, instance_pk)
        if record.instance_id:
            try:
                self._provider_for(db, record).destroy_instance(record.instance_id)
            except GpuProviderError as exc:
                logger.warning("Terminate call failed for %s: %s", instance_pk, exc)
        record.status = GpuInstanceStatus.TERMINATED
        record.destroy_reason = destroy_reason or record.destroy_reason or "manual_destroy"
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
        record.last_synced_at = datetime.now(timezone.utc)
        if status.raw:
            record.provider_status_raw = json.dumps(
                {"state": status.state.value, "raw": status.raw}
            )[:8000]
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
    def _dispatch_bootstrap(instance_pk: str) -> None:
        try:
            from backend.workers.gpu_lifecycle_tasks import bootstrap_gpu_instance

            bootstrap_gpu_instance.delay(instance_pk)
            return
        except Exception as exc:  # noqa: BLE001
            logger.warning("Celery bootstrap dispatch failed (%s); running in thread.", exc)

        import threading

        from backend.models.database import SessionLocal

        def _run() -> None:
            session = SessionLocal()
            try:
                GpuManager().bootstrap(session, instance_pk)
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
            "provider_instance_id": record.instance_id,
            "catalog_id": record.catalog_id,
            "instance_id": record.instance_id,
            "gpu_type": record.gpu_type,
            "ip_address": record.ip_address,
            "region": record.region,
            "hourly_cost": record.hourly_cost,
            "status": record.status.value,
            "display_status": _display_status(record),
            "bootstrap_status": record.bootstrap_status.value if record.bootstrap_status else None,
            "bootstrap_step": record.bootstrap_step,
            "bootstrap_progress": bootstrap_progress(record),
            "ready_for_training": record.bootstrap_status == GpuBootstrapStatus.READY
            and record.status == GpuInstanceStatus.READY,
            "health_status": record.health_status.value if record.health_status else None,
            "gpu_ready_at": record.gpu_ready_at.isoformat() if record.gpu_ready_at else None,
            "last_health_check": record.last_health_check.isoformat()
            if record.last_health_check
            else None,
            "last_synced_at": record.last_synced_at.isoformat() if record.last_synced_at else None,
            "failure_reason": record.failure_reason,
            "destroy_reason": record.destroy_reason,
            "destroyed_at": record.terminated_at.isoformat() if record.terminated_at else None,
            "retry_count": record.retry_count,
            "last_error": record.last_error,
            "next_retry_at": record.next_retry_at.isoformat() if record.next_retry_at else None,
            **_cost_fields(record),
            "gpu_details": gpu_details,
            "training_job_id": record.training_job_id,
            "created_by": record.created_by,
            "error_message": record.error_message,
            "created_at": record.created_at.isoformat() if record.created_at else None,
            "updated_at": record.updated_at.isoformat() if record.updated_at else None,
            "terminated_at": record.terminated_at.isoformat() if record.terminated_at else None,
        }


def _display_status(record: GpuInstanceRecord) -> str:
    if record.status == GpuInstanceStatus.TERMINATED:
        return "DESTROYED"
    if record.status == GpuInstanceStatus.BOOTING and record.bootstrap_status:
        if record.bootstrap_status != GpuBootstrapStatus.READY:
            return "BOOTSTRAPPING"
    return record.status.value


def _cost_fields(record: GpuInstanceRecord) -> dict[str, Any]:
    start = _as_utc(record.gpu_ready_at or record.created_at)
    end = _as_utc(record.terminated_at) or datetime.now(timezone.utc)
    seconds = max(int((end - start).total_seconds()), 0) if start else 0
    hours = seconds / 3600.0
    hourly = float(record.hourly_cost or 0.0)
    return {
        "running_time_seconds": seconds,
        "running_time_display": _format_duration(seconds),
        "estimated_cost": round(hours * hourly, 4),
    }


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _format_duration(total_seconds: int) -> str:
    if total_seconds <= 0:
        return "0m"
    hours, remainder = divmod(total_seconds, 3600)
    minutes, _ = divmod(remainder, 60)
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"
