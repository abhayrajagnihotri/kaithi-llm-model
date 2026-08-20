"""Google Cloud Compute Engine API helpers for GPU lifecycle."""

from __future__ import annotations

import io
import json
import logging
import re
from typing import Any

from backend.gpu.domain import GpuProviderError

logger = logging.getLogger(__name__)

_GCP_SCOPES = ("https://www.googleapis.com/auth/cloud-platform",)
_PROJECT_ID_RE = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")


def normalize_gcp_provider_name(name: str) -> str:
    """Map user-facing aliases to the canonical provider slug."""
    slug = name.strip().lower().replace("-", "_")
    if slug in {"gcp", "google", "googlecloud"}:
        return "google_cloud"
    return slug


def parse_service_account_json(raw: str) -> dict[str, Any]:
    cleaned = (raw or "").strip()
    if not cleaned:
        raise GpuProviderError("GCP service account JSON is required.")
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise GpuProviderError("GCP service account JSON is invalid.") from exc
    if not isinstance(parsed, dict):
        raise GpuProviderError("GCP service account JSON must be an object.")
    if not parsed.get("client_email") or not parsed.get("private_key"):
        raise GpuProviderError("GCP service account JSON is missing client_email or private_key.")
    return parsed


def validate_project_id(project_id: str) -> None:
    cleaned = (project_id or "").strip()
    if not cleaned:
        raise GpuProviderError("GCP project ID is required.")
    if not _PROJECT_ID_RE.match(cleaned):
        raise GpuProviderError(
            f"Invalid GCP project ID '{cleaned}'. "
            "Use 6-30 lowercase letters, digits, or hyphens."
        )


def ssh_public_key_from_private(private_key: str, *, username: str = "ubuntu") -> str:
    """Derive an OpenSSH authorized_keys line from a private key PEM."""
    if not (private_key or "").strip():
        raise GpuProviderError("SSH private key is required for GCP GPU instances.")
    try:
        import paramiko
    except ImportError as exc:  # pragma: no cover
        raise GpuProviderError("paramiko is required for GCP SSH key handling.") from exc

    key_file = io.StringIO(private_key.strip())
    for loader in (
        paramiko.RSAKey.from_private_key,
        paramiko.ECDSAKey.from_private_key,
        paramiko.Ed25519Key.from_private_key,
    ):
        try:
            key_file.seek(0)
            pkey = loader(key_file)
            return f"{username}:{pkey.get_name()} {pkey.get_base64()}"
        except Exception:
            continue
    raise GpuProviderError("Could not parse SSH private key for GCP instance access.")


class GcpComputeClient:
    """Thin wrapper around the Compute Engine v1 REST API."""

    def __init__(
        self,
        *,
        service_account_json: str,
        project_id: str,
        region: str = "us-central1",
        zone: str = "us-central1-a",
    ) -> None:
        validate_project_id(project_id)
        sa_info = parse_service_account_json(service_account_json)
        if sa_info.get("project_id") and sa_info["project_id"] != project_id:
            logger.warning(
                "GCP service account project_id=%s differs from configured project_id=%s",
                sa_info.get("project_id"),
                project_id,
            )

        self.project_id = project_id.strip()
        self.region = (region or "us-central1").strip()
        self.zone = (zone or f"{self.region}-a").strip()
        self._service_account_json = service_account_json
        self._compute = None

    def _build_client(self):
        if self._compute is not None:
            return self._compute
        try:
            from google.oauth2 import service_account
            from googleapiclient import discovery
        except ImportError as exc:  # pragma: no cover
            raise GpuProviderError(
                "google-auth and google-api-python-client are required for GCP."
            ) from exc

        credentials = service_account.Credentials.from_service_account_info(
            parse_service_account_json(self._service_account_json),
            scopes=list(_GCP_SCOPES),
        )
        self._compute = discovery.build(
            "compute",
            "v1",
            credentials=credentials,
            cache_discovery=False,
        )
        return self._compute

    def validate_connection(self) -> dict[str, Any]:
        """Verify project access, region, zone, and Compute Engine API availability."""
        compute = self._build_client()
        details: dict[str, Any] = {
            "project_id": self.project_id,
            "region": self.region,
            "zone": self.zone,
        }
        try:
            project = compute.projects().get(project=self.project_id).execute()
            details["project_name"] = project.get("name")
        except Exception as exc:
            return {
                "ok": False,
                "message": f"GCP authentication or project access failed: {exc}",
                "details": details,
            }

        try:
            compute.regions().get(project=self.project_id, region=self.region).execute()
        except Exception as exc:
            return {
                "ok": False,
                "message": f"GCP region '{self.region}' is not accessible: {exc}",
                "details": details,
            }

        try:
            compute.zones().get(project=self.project_id, zone=self.zone).execute()
        except Exception as exc:
            return {
                "ok": False,
                "message": f"GCP zone '{self.zone}' is not accessible: {exc}",
                "details": details,
            }

        try:
            accelerators = self.list_accelerator_types()
            details["accelerator_types"] = len(accelerators)
        except Exception as exc:
            return {
                "ok": False,
                "message": f"GCP Compute Engine API permission check failed: {exc}",
                "details": details,
            }

        quota_warning = self.check_gpu_quota_warning()
        if quota_warning:
            details["quota_warning"] = quota_warning

        return {
            "ok": True,
            "message": "Google Cloud credentials valid.",
            "details": details,
        }

    def list_accelerator_types(self) -> list[dict[str, Any]]:
        compute = self._build_client()
        response = (
            compute.acceleratorTypes()
            .list(project=self.project_id, zone=self.zone)
            .execute()
        )
        return list(response.get("items") or [])

    def accelerator_available(self, accelerator_type: str) -> bool:
        slug = (accelerator_type or "").strip()
        if not slug:
            return True
        available = {item.get("name", "") for item in self.list_accelerator_types()}
        return slug in available

    def check_gpu_quota_warning(self) -> str | None:
        """Return a user-facing warning when GPU quota appears exhausted."""
        compute = self._build_client()
        try:
            response = (
                compute.regions()
                .get(project=self.project_id, region=self.region)
                .execute()
            )
        except Exception:
            return None

        for metric in response.get("quotas") or []:
            name = str(metric.get("metric", "")).upper()
            if "GPU" not in name:
                continue
            usage = float(metric.get("usage", 0) or 0)
            limit = float(metric.get("limit", 0) or 0)
            if limit > 0 and usage >= limit:
                return (
                    f"GPU quota may be exhausted in {self.region} "
                    f"({name}: {usage}/{limit}). Request a quota increase in GCP Console."
                )
        return None

    def insert_instance(self, body: dict[str, Any]) -> dict[str, Any]:
        compute = self._build_client()
        try:
            return (
                compute.instances()
                .insert(project=self.project_id, zone=self.zone, body=body)
                .execute()
            )
        except Exception as exc:
            message = str(exc)
            if "QUOTA_EXCEEDED" in message.upper() or "quota" in message.lower():
                raise GpuProviderError(
                    f"GCP GPU quota exceeded in zone {self.zone}: {message}"
                ) from exc
            if "ZONE_RESOURCE_POOL_EXHAUSTED" in message.upper():
                raise GpuProviderError(
                    f"GCP GPU unavailable in zone {self.zone}: {message}"
                ) from exc
            raise GpuProviderError(f"GCP instance creation failed: {message}") from exc

    def get_instance(self, instance_id: str) -> dict[str, Any]:
        compute = self._build_client()
        return (
            compute.instances()
            .get(project=self.project_id, zone=self.zone, instance=instance_id)
            .execute()
        )

    def start_instance(self, instance_id: str) -> None:
        compute = self._build_client()
        compute.instances().start(
            project=self.project_id, zone=self.zone, instance=instance_id
        ).execute()

    def stop_instance(self, instance_id: str) -> None:
        compute = self._build_client()
        compute.instances().stop(
            project=self.project_id, zone=self.zone, instance=instance_id
        ).execute()

    def reset_instance(self, instance_id: str) -> None:
        compute = self._build_client()
        compute.instances().reset(
            project=self.project_id, zone=self.zone, instance=instance_id
        ).execute()

    def delete_instance(self, instance_id: str) -> None:
        compute = self._build_client()
        try:
            compute.instances().delete(
                project=self.project_id, zone=self.zone, instance=instance_id
            ).execute()
        except Exception as exc:
            if "notFound" in str(exc):
                return
            raise GpuProviderError(f"GCP instance deletion failed: {exc}") from exc
