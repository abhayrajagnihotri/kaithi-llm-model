"""Build environment variables for the kaithi-training-worker container."""

from __future__ import annotations

from backend.config.settings import get_settings
from backend.config.storage_paths import get_storage_paths
from backend.utils.huggingface_auth import huggingface_env_vars


def build_training_worker_env(*, purpose: str, provider: str) -> dict[str, str]:
    """Non-secret and secret env vars injected into the remote worker container."""
    settings = get_settings()
    paths = get_storage_paths()

    env: dict[str, str] = {
        "GPU_PROVIDER": provider,
        "GPU_PURPOSE": purpose,
        "TRAINING_SIMULATION": "false",
        "SPACE_ACCESS_KEY": settings.s3_access_key or "",
        "SPACE_SECRET_KEY": settings.s3_secret_key or "",
        "SPACE_BUCKET": settings.s3_bucket or "",
        "SPACE_REGION": settings.s3_region or "",
        "MODEL_PATH": paths.folder_models,
        "DATASET_PATH": "/workspace/dataset",
        "MODEL_OUTPUT_PATH": "/workspace/output",
        "STORAGE_BACKEND": settings.resolved_storage_backend,
        "TRAINING_WORKSPACE": "/workspace",
    }
    if settings.s3_endpoint:
        env["S3_ENDPOINT"] = settings.s3_endpoint
    env.update(huggingface_env_vars())
    return {k: v for k, v in env.items() if v}
