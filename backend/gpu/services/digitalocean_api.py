"""DigitalOcean REST API client for GPU catalog sync and spawn pre-flight checks."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any

import httpx

from backend.gpu.domain import GpuProviderError

logger = logging.getLogger(__name__)

_DO_API = "https://api.digitalocean.com/v2"
_GPU_SLUG_PREFIX = "gpu-"


def is_missing_tag_permission(error_message: str) -> bool:
    """True when the DO token cannot create or assign resource tags."""
    msg = (error_message or "").lower()
    return "tag:create" in msg or ("403" in msg and "tag" in msg)


@dataclass(frozen=True)
class DigitalOceanSize:
    slug: str
    description: str
    vcpus: int
    memory_mb: int
    disk_gb: int
    price_hourly: float
    regions: tuple[str, ...]
    gpu_name: str
    vram_gb: float


def regions_for_gpu_size(size: DigitalOceanSize, *, default_region: str = "") -> tuple[str, ...]:
    """Resolve deployable regions when DigitalOcean /v2/sizes omits the regions field."""
    if size.regions:
        return size.regions
    region = (default_region or "").strip()
    return (region,) if region else ()


class DigitalOceanApiClient:
    """Thin wrapper around the DigitalOcean v2 API."""

    def __init__(self, api_token: str) -> None:
        token = (api_token or "").strip()
        if not token:
            raise GpuProviderError("DigitalOcean API token is required.")
        self._token = token

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }

    def _request(self, method: str, path: str, *, params: dict | None = None) -> dict[str, Any]:
        url = f"{_DO_API}{path}"
        try:
            with httpx.Client(timeout=60.0) as client:
                response = client.request(
                    method,
                    url,
                    headers=self._headers(),
                    params=params,
                )
        except httpx.HTTPError as exc:
            raise GpuProviderError(f"DigitalOcean request failed: {exc}") from exc

        if response.status_code == 401:
            raise GpuProviderError("DigitalOcean credentials invalid.")
        if response.status_code >= 400:
            raise GpuProviderError(
                f"DigitalOcean API error ({response.status_code}): {response.text[:400]}"
            )
        return response.json() if response.content else {}

    def validate_token(self) -> dict[str, Any]:
        """Confirm token via GET /v2/account."""
        try:
            account = self._request("GET", "/account").get("account", {})
        except GpuProviderError as exc:
            return {"ok": False, "message": str(exc), "details": {}}
        if not account:
            return {"ok": False, "message": "DigitalOcean credentials invalid.", "details": {}}
        return {
            "ok": True,
            "message": "DigitalOcean token valid.",
            "details": {
                "email": account.get("email"),
                "status": account.get("status"),
                "droplet_limit": account.get("droplet_limit"),
            },
        }

    def list_all_sizes(self) -> list[dict[str, Any]]:
        sizes: list[dict[str, Any]] = []
        page = 1
        while True:
            payload = self._request("GET", "/sizes", params={"per_page": 200, "page": page})
            batch = payload.get("sizes") or []
            sizes.extend(batch)
            links = payload.get("links") or {}
            if not links.get("pages", {}).get("next"):
                break
            page += 1
        return sizes

    def list_gpu_sizes(self) -> list[DigitalOceanSize]:
        result: list[DigitalOceanSize] = []
        for raw in self.list_all_sizes():
            slug = str(raw.get("slug") or "")
            if not slug.startswith(_GPU_SLUG_PREFIX):
                continue
            regions = tuple(str(r) for r in (raw.get("regions") or []) if r)
            gpu_name, vram_gb = _parse_gpu_metadata(slug, str(raw.get("description") or ""))
            result.append(
                DigitalOceanSize(
                    slug=slug,
                    description=str(raw.get("description") or slug),
                    vcpus=int(raw.get("vcpus") or 0),
                    memory_mb=int(raw.get("memory") or 0),
                    disk_gb=int(raw.get("disk") or 0),
                    price_hourly=float(raw.get("price_hourly") or 0.0),
                    regions=regions,
                    gpu_name=gpu_name,
                    vram_gb=vram_gb,
                )
            )
        return result

    def list_regions(self) -> list[dict[str, Any]]:
        payload = self._request("GET", "/regions", params={"per_page": 200})
        return list(payload.get("regions") or [])

    def list_ssh_keys(self) -> list[dict[str, Any]]:
        payload = self._request("GET", "/account/keys", params={"per_page": 200})
        return list(payload.get("ssh_keys") or [])

    def ssh_key_exists(self, ssh_key_id: str) -> bool:
        key_id = (ssh_key_id or "").strip()
        if not key_id:
            return False
        keys = self.list_ssh_keys()
        for key in keys:
            if str(key.get("id")) == key_id or str(key.get("fingerprint")) == key_id:
                return True
            if str(key.get("name")) == key_id:
                return True
        return False

    def size_available_in_region(
        self,
        size_slug: str,
        region: str,
        *,
        default_region: str = "",
    ) -> bool:
        slug = (size_slug or "").strip()
        region_slug = (region or "").strip()
        if not slug or not region_slug:
            return False
        fallback = (default_region or "").strip()
        for size in self.list_gpu_sizes():
            if size.slug == slug:
                resolved = regions_for_gpu_size(
                    size,
                    default_region=fallback or region_slug,
                )
                available = region_slug in resolved
                logger.debug(
                    "DO size region check slug=%s target_region=%s api_regions=%s "
                    "resolved_regions=%s default_region=%s available=%s",
                    slug,
                    region_slug,
                    list(size.regions),
                    list(resolved),
                    fallback or None,
                    available,
                )
                return available
        return False

    def get_size(self, size_slug: str) -> DigitalOceanSize | None:
        slug = (size_slug or "").strip()
        for size in self.list_gpu_sizes():
            if size.slug == slug:
                return size
        return None

    def regions_with_gpu_availability(self, *, default_region: str = "") -> dict[str, Any]:
        """Return regions and GPU sizes with per-region availability."""
        gpu_sizes = self.list_gpu_sizes()
        regions_meta = {r.get("slug"): r for r in self.list_regions() if r.get("slug")}
        size_payloads = []
        region_map: dict[str, dict[str, Any]] = {}

        for size in gpu_sizes:
            resolved_regions = regions_for_gpu_size(size, default_region=default_region)
            size_payloads.append(
                {
                    "external_sku_id": size.slug,
                    "instance_type": size.slug,
                    "gpu_name": size.gpu_name,
                    "vram_gb": size.vram_gb,
                    "cpu_cores": size.vcpus,
                    "ram_gb": round(size.memory_mb / 1024.0, 2),
                    "hourly_cost": size.price_hourly,
                    "regions": list(resolved_regions),
                    "description": size.description,
                }
            )
            for region in resolved_regions:
                entry = region_map.setdefault(
                    region,
                    {
                        "slug": region,
                        "name": (regions_meta.get(region) or {}).get("name", region),
                        "available": (regions_meta.get(region) or {}).get("available", True),
                        "gpu_sizes": [],
                    },
                )
                if size.slug not in entry["gpu_sizes"]:
                    entry["gpu_sizes"].append(size.slug)

        return {
            "regions": sorted(region_map.values(), key=lambda item: item["slug"]),
            "sizes": size_payloads,
        }


def _parse_gpu_metadata(slug: str, description: str) -> tuple[str, float]:
    vram_match = re.search(r"(\d+)gb", slug, re.IGNORECASE)
    vram_gb = float(vram_match.group(1)) if vram_match else 0.0

    slug_lower = slug.lower()
    if "h100" in slug_lower:
        count_match = re.search(r"x(\d+)", slug_lower)
        count = int(count_match.group(1)) if count_match else 1
        name = f"NVIDIA H100 ({count}x)" if count > 1 else "NVIDIA H100"
    elif "l40s" in slug_lower:
        name = "NVIDIA L40S"
    elif "a100" in slug_lower:
        name = "NVIDIA A100"
    elif description:
        name = description.split(",")[0].strip() or slug
    else:
        name = slug

    return name, vram_gb
