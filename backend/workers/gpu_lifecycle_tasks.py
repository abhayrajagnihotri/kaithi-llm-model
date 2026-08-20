"""GPU lifecycle Celery tasks (provisioning, bootstrap, sync, health, cleanup)."""

from __future__ import annotations

import logging

from backend.models.database import SessionLocal
from backend.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="gpu.provision", bind=True, max_retries=3)
def provision_gpu_instance(self, instance_pk: str, instance_type: str, region: str) -> dict:
    """Provision a GPU instance created via the GPU manager."""
    from backend.gpu.services.gpu_manager import GpuManager
    from backend.gpu.services.retry_policy import exponential_backoff_delay, is_transient_cloud_error

    db = SessionLocal()
    try:
        logger.info(
            "Provisioning GPU instance %s (%s) attempt %s",
            instance_pk,
            instance_type,
            self.request.retries + 1,
        )
        GpuManager().provision(
            db, instance_pk, instance_type=instance_type, region=region
        )
        record = GpuManager().get_record(db, instance_pk)
        record.retry_count = 0
        record.last_error = None
        record.next_retry_at = None
        db.commit()
        return {"instance_pk": instance_pk, "status": "provisioned"}
    except Exception as exc:
        if is_transient_cloud_error(str(exc)) and self.request.retries < self.max_retries:
            GpuManager().record_operation_failure(
                db,
                instance_pk,
                str(exc),
                retry_index=self.request.retries + 1,
            )
            countdown = exponential_backoff_delay(self.request.retries)
            logger.warning(
                "Transient provision failure for %s — retry in %ss: %s",
                instance_pk,
                countdown,
                exc,
            )
            raise self.retry(exc=exc, countdown=countdown)
        raise
    finally:
        db.close()


@celery_app.task(
    name="gpu.bootstrap",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def bootstrap_gpu_instance(self, instance_pk: str) -> dict:
    """Bootstrap a provisioned GPU VM for training (SSH + Docker + worker)."""
    from backend.gpu.services.bootstrap_service import BootstrapTransientError
    from backend.gpu.services.gpu_manager import GpuManager
    from backend.gpu.services.retry_policy import exponential_backoff_delay

    db = SessionLocal()
    try:
        logger.info("Bootstrapping GPU instance %s (attempt %s)", instance_pk, self.request.retries + 1)
        GpuManager().bootstrap(db, instance_pk)
        return {"instance_pk": instance_pk, "status": "ready"}
    except BootstrapTransientError as exc:
        GpuManager().record_operation_failure(
            db,
            instance_pk,
            str(exc),
            retry_index=self.request.retries + 1,
        )
        countdown = exponential_backoff_delay(self.request.retries)
        logger.warning(
            "Transient bootstrap failure for %s (retry %s/%s in %ss): %s",
            instance_pk,
            self.request.retries + 1,
            self.max_retries,
            countdown,
            exc,
        )
        raise self.retry(exc=exc, countdown=countdown)
    finally:
        db.close()


@celery_app.task(name="gpu.sync_all", bind=True, max_retries=3)
def sync_all_gpu_instances(self) -> dict:
    """Scheduled reconciliation of cloud provider state with gpu_instances."""
    from backend.gpu.services.lifecycle_ops import GpuLifecycleWorkerService
    from backend.gpu.services.retry_policy import exponential_backoff_delay, is_transient_cloud_error

    db = SessionLocal()
    try:
        return GpuLifecycleWorkerService().run_scheduled_sync(db)
    except Exception as exc:
        if is_transient_cloud_error(str(exc)) and self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=exponential_backoff_delay(self.request.retries))
        raise
    finally:
        db.close()


@celery_app.task(name="gpu.health_check_all", bind=True, max_retries=3)
def health_check_all_gpu_instances(self) -> dict:
    from backend.gpu.services.lifecycle_ops import GpuLifecycleWorkerService
    from backend.gpu.services.retry_policy import exponential_backoff_delay, is_transient_cloud_error

    db = SessionLocal()
    try:
        return GpuLifecycleWorkerService().run_scheduled_health(db)
    except Exception as exc:
        if is_transient_cloud_error(str(exc)) and self.request.retries < self.max_retries:
            raise self.retry(exc=exc, countdown=exponential_backoff_delay(self.request.retries))
        raise
    finally:
        db.close()


@celery_app.task(name="gpu.cleanup_idle", bind=True, max_retries=1)
def cleanup_idle_gpu_instances(self) -> dict:
    from backend.gpu.services.lifecycle_ops import GpuLifecycleWorkerService

    db = SessionLocal()
    try:
        return GpuLifecycleWorkerService().run_scheduled_cleanup(db)
    finally:
        db.close()
