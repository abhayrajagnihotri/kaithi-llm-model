"""Cloud → database GPU instance reconciliation."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.gpu.domain import GpuProviderError, ProviderState
from backend.gpu.providers.factory import create_provider
from backend.models.cloud_provider import CloudProvider
from backend.models.gpu_instance import (
    GpuInstanceRecord,
    GpuInstanceStatus,
    TERMINAL_GPU_STATUSES,
)

logger = logging.getLogger(__name__)

_KAITHI_TAG = "kaithi-gpu-worker"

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


class GpuSyncService:
    """Reconcile provider-reported state with persisted gpu_instances rows."""

    def sync_instance(self, db: Session, instance_pk: str) -> dict[str, Any]:
        record = db.get(GpuInstanceRecord, instance_pk)
        if record is None:
            raise ValueError(f"GPU instance '{instance_pk}' not found.")
        if not record.instance_id:
            return {"instance_id": instance_pk, "skipped": True, "reason": "not_provisioned"}

        provider = self._provider_for(db, record)
        try:
            cloud = provider.get_instance_status(record.instance_id)
        except GpuProviderError as exc:
            self._log_event(record.id, action="sync", status="failed", error=str(exc))
            raise

        changes = self._apply_cloud_state(record, cloud)
        record.last_synced_at = datetime.now(timezone.utc)
        db.commit()
        self._log_event(record.id, action="sync", status="success", changes=changes)
        return {"instance_id": record.id, "changes": changes, "status": record.status.value}

    def sync_all(self, db: Session) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(GpuInstanceRecord).where(
                    GpuInstanceRecord.instance_id != "",
                    GpuInstanceRecord.status.notin_(list(TERMINAL_GPU_STATUSES)),
                )
            )
        )
        synced = failed = 0
        errors: list[dict[str, str]] = []
        for record in rows:
            try:
                self.sync_instance(db, record.id)
                synced += 1
            except Exception as exc:  # noqa: BLE001
                failed += 1
                errors.append({"instance_id": record.id, "error": str(exc)[:300]})
                logger.warning("Sync failed for GPU %s: %s", record.id, exc)

        self._reconcile_orphans(db)
        summary = {"synced": synced, "failed": failed, "total": len(rows), "errors": errors}
        logger.info(json.dumps({"event": "gpu_sync_all", **summary}))
        return summary

    def _reconcile_orphans(self, db: Session) -> None:
        """Log cloud instances tagged for Kaithi that have no DB row (audit only)."""
        providers = db.scalars(select(CloudProvider)).all()
        known_ids = {
            row.instance_id
            for row in db.scalars(
                select(GpuInstanceRecord).where(GpuInstanceRecord.instance_id != "")
            )
        }
        for provider_record in providers:
            name = provider_record.provider_name
            if name not in {"digitalocean", "aws", "runpod"}:
                continue
            try:
                driver = create_provider(name, cloud_provider_record=provider_record)
                cloud_instances = driver.list_instances(tag=_KAITHI_TAG)
            except Exception as exc:  # noqa: BLE001
                logger.debug("Orphan scan skipped for %s: %s", name, exc)
                continue
            for cloud in cloud_instances:
                if cloud.instance_id not in known_ids:
                    logger.info(
                        json.dumps(
                            {
                                "event": "gpu_sync_orphan",
                                "provider": name,
                                "provider_instance_id": cloud.instance_id,
                                "state": cloud.state.value,
                            }
                        )
                    )

    @staticmethod
    def _apply_cloud_state(record: GpuInstanceRecord, cloud) -> dict[str, Any]:
        changes: dict[str, Any] = {}
        previous_status = record.status

        mapped = _STATE_TO_STATUS.get(cloud.state)
        if cloud.state == ProviderState.TERMINATED:
            record.status = GpuInstanceStatus.TERMINATED
            record.terminated_at = record.terminated_at or datetime.now(timezone.utc)
            if not record.destroy_reason:
                record.destroy_reason = "cloud_terminated"
            changes["status"] = "TERMINATED"
        elif mapped and not (
            record.status == GpuInstanceStatus.RUNNING
            and mapped == GpuInstanceStatus.READY
            and record.training_job_id
        ):
            if record.status != mapped:
                changes["status"] = mapped.value
            record.status = mapped

        if cloud.public_ip and record.ip_address != cloud.public_ip:
            record.ip_address = cloud.public_ip
            changes["ip_address"] = cloud.public_ip
        if cloud.region and record.region != cloud.region:
            record.region = cloud.region
            changes["region"] = cloud.region
        if cloud.instance_type and record.gpu_type != cloud.instance_type:
            gpu_name = (cloud.raw or {}).get("gpu_name")
            if gpu_name:
                record.gpu_type = gpu_name
                changes["gpu_type"] = gpu_name

        raw_payload = {
            "state": cloud.state.value,
            "raw": cloud.raw,
            "instance_type": cloud.instance_type,
        }
        record.provider_status_raw = json.dumps(raw_payload)[:8000]

        if previous_status != record.status:
            changes["previous_status"] = previous_status.value
        return changes

    @staticmethod
    def _provider_for(db: Session, record: GpuInstanceRecord):
        provider_record = None
        if record.provider_id:
            provider_record = db.get(CloudProvider, record.provider_id)
        if provider_record is None:
            provider_record = db.scalar(
                select(CloudProvider).where(CloudProvider.provider_name == record.provider)
            )
        return create_provider(record.provider, cloud_provider_record=provider_record)

    @staticmethod
    def _log_event(
        instance_id: str,
        *,
        action: str,
        status: str,
        error: str | None = None,
        changes: dict | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "event": "gpu_sync",
            "instance_id": instance_id,
            "action": action,
            "status": status,
        }
        if error:
            payload["error"] = error[:500]
        if changes:
            payload["changes"] = changes
        logger.info(json.dumps(payload))
