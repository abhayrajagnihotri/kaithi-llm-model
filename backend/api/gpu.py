"""GPU provider status API."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from backend.services.gpu_provider.factory import get_gpu_provider, get_gpu_provider_info

router = APIRouter(prefix="/gpu", tags=["GPU"])


class GpuProviderResponse(BaseModel):
    provider: str = Field(..., description="Active GPU provider from GPU_PROVIDER env")
    configured: bool = Field(..., description="True when required credentials are present")


@router.get(
    "/provider",
    response_model=GpuProviderResponse,
    summary="Active GPU provider (from GPU_PROVIDER env)",
)
def gpu_provider_status() -> GpuProviderResponse:
    """Return the selected GPU provider without exposing secrets or calling cloud APIs."""
    info = get_gpu_provider_info()
    if info["provider"] not in ("local", "digitalocean", "aws"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Unknown GPU_PROVIDER '{info['provider']}'. "
                "Supported: aws, digitalocean, local."
            ),
        )
    # Confirm factory can instantiate the provider class (selection only).
    get_gpu_provider()
    return GpuProviderResponse(provider=str(info["provider"]), configured=bool(info["configured"]))
