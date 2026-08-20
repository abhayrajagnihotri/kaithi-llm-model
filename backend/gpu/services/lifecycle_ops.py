"""Periodic GPU health monitoring and idle resource cleanup."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config.settings import get_settings
from backend.gpu.services.bootstrap_service import GpuBootstrapService
from backend.gpu.services.sync_service import GpuSyncService
from backend.models.gpu_instance import (
    GpuBootstrapStatus,
    GpuHealthStatus,
    GpuInstanceRecord,
    GpuInstanceStatus,
    TERMINAL_GPU_STATUSES,
)

logger = logging.getLogger(__name__)


class GpuHealthMonitorService:
    """Run health checks and persist health_status on gpu_instances."""

    def check_instance(self, db: Session, instance_pk: str) -> dict[str, Any]:
        record = db.get(GpuInstanceRecord, instance_pk)
        if record is None:
            raise ValueError(f"GPU instance '{instance_pk}' not found.")

        health = GpuBootstrapService().health_check(db, instance_pk)
        record.health_status = self._map_health_status(health)
        record.last_health_check = datetime.now(timezone.utc)
        db.commit()
        logger.info(
            json.dumps(
                {
                    "event": "gpu_health_check",
                    "instance_id": instance_pk,
                    "health_status": record.health_status.value if record.health_status else None,
                    "status": health.get("status"),
                }
            )
        )
        return health

    def check_all(self, db: Session) -> dict[str, Any]:
        rows = list(
            db.scalars(
                select(GpuInstanceRecord).where(
                    GpuInstanceRecord.status.notin_(list(TERMINAL_GPU_STATUSES)),
                    GpuInstanceRecord.bootstrap_status == GpuBootstrapStatus.READY,
                )
            )
        )
        checked = failed = 0
        for record in rows:
            try:
                self.check_instance(db, record.id)
                checked += 1
            except Exception as exc:  # noqa: BLE001
                failed += 1
                logger.warning("Health check failed for %s: %s", record.id, exc)
        return {"checked": checked, "failed": failed, "total": len(rows)}

    @staticmethod
    def _map_health_status(health: dict[str, Any]) -> GpuHealthStatus:
        status = str(health.get("status") or "").lower()
        if status == "healthy":
            return GpuHealthStatus.HEALTHY
        if status == "bootstrapping":
            return GpuHealthStatus.WARNING
        if status == "unhealthy":
            return GpuHealthStatus.FAILED
        return GpuHealthStatus.UNKNOWN


class GpuCleanupService:
    """Notify and optionally stop/destroy idle GPU instances."""

    def run(self, db: Session) -> dict[str, Any]:
        settings = get_settings()
        idle_hours = max(int(getattr(settings, "gpu_idle_timeout_hours", 24) or 24), 1)
        cutoff = datetime.now(timezone.utc) - timedelta(hours=idle_hours)
        auto_stop = bool(getattr(settings, "gpu_auto_stop_idle", False))
        auto_destroy = bool(getattr(settings, "gpu_auto_destroy_idle", False))

        candidates = list(
            db.scalars(
                select(GpuInstanceRecord).where(
                    GpuInstanceRecord.status == GpuInstanceStatus.READY,
                    GpuInstanceRecord.training_job_id.is_(None),
                    GpuInstanceRecord.bootstrap_status == GpuBootstrapStatus.READY,
                )
            )
        )

        notified = stopped = destroyed = 0
        for record in candidates:
            idle_since = record.last_idle_at or record.gpu_ready_at or record.updated_at
            if idle_since is None or idle_since > cutoff:
                continue

            notified += 1
            logger.info(
                json.dumps(
                    {
                        "event": "gpu_idle_detected",
                        "instance_id": record.id,
                        "idle_since": idle_since.isoformat(),
                        "auto_stop": auto_stop,
                        "auto_destroy": auto_destroy,
                    }
                )
            )

            if auto_destroy:
                from backend.gpu.services.gpu_manager import GpuManager

                GpuManager().delete(
                    db,
                    record.id,
                    destroy_reason=f"idle_over_{idle_hours}h_auto_destroy",
                )
                destroyed += 1
            elif auto_stop:
                from backend.gpu.services.gpu_manager import GpuManager

                GpuManager().stop(db, record.id)
                record.destroy_reason = record.destroy_reason or f"idle_over_{idle_hours}h_auto_stop"
                stopped += 1
                db.commit()

        return {
            "notified": notified,
            "stopped": stopped,
            "destroyed": destroyed,
            "idle_hours_threshold": idle_hours,
        }


class GpuLifecycleWorkerService:
    """Scheduled worker entrypoints (sync + health + cleanup)."""

    def run_scheduled_sync(self, db: Session) -> dict[str, Any]:
        return GpuSyncService().sync_all(db)

    def run_scheduled_health(self, db: Session) -> dict[str, Any]:
        return GpuHealthMonitorService().check_all(db)

    def run_scheduled_cleanup(self, db: Session) -> dict[str, Any]:
        return GpuCleanupService().run(db)
