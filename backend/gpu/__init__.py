"""Clean GPU lifecycle management package.

Layering (top depends on bottom only):

    backend/api/gpu_lifecycle.py        # REST surface
        -> backend/gpu/services/gpu_manager.py        # DB-facing orchestration
            -> backend/gpu/services/provisioning_service.py   # bootstrap/cloud-init
            -> backend/gpu/providers/*                # cloud-agnostic provider drivers
                -> backend/gpu/domain.py              # shared value objects

Providers never touch the database; the manager never embeds provider-specific logic.
"""
