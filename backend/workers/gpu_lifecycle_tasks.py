"""GPU lifecycle Celery tasks (async provisioning of pool instances)."""

from __future__ import annotations

import logging

from backend.models.database import SessionLocal
from backend.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="gpu.provision", bind=True, max_retries=0)
def provision_gpu_instance(self, instance_pk: str, instance_type: str, region: str) -> dict:
    """Provision a GPU instance created via the GPU manager.

    Failures are recorded on the instance row (status FAILED) by the manager, so
    we never retry here — an admin retries by deleting and re-spawning.
    """
    from backend.gpu.services.gpu_manager import GpuManager

    db = SessionLocal()
    try:
        logger.info("Provisioning GPU instance %s (%s)", instance_pk, instance_type)
        GpuManager().provision(
            db, instance_pk, instance_type=instance_type, region=region
        )
        return {"instance_pk": instance_pk, "status": "done"}
    finally:
        db.close()
