"""Provider registry + credential resolution.

Maps a provider name (+ optional ``CloudProvider`` DB record) onto a concrete
:class:`GpuProvider` driver. Credentials come from the encrypted DB record when
present, otherwise from environment settings.
"""

from __future__ import annotations

import json
import logging

from backend.config.settings import get_settings
from backend.gpu.domain import GpuProviderError, ProviderCredentials
from backend.gpu.providers.aws_provider import AwsGpuProvider
from backend.gpu.providers.base import GpuProvider
from backend.gpu.providers.digitalocean_provider import DigitalOceanGpuProvider
from backend.gpu.providers.gcp_provider import GcpGpuProvider
from backend.gpu.providers.runpod_provider import RunPodGpuProvider
from backend.services.credential_encryption import decrypt_secret
from backend.services.cloud_provider_credentials import provider_record_is_configured

logger = logging.getLogger(__name__)

_REGISTRY: dict[str, type[GpuProvider]] = {
    "aws": AwsGpuProvider,
    "digitalocean": DigitalOceanGpuProvider,
    "google_cloud": GcpGpuProvider,
    "runpod": RunPodGpuProvider,
}


def supported_providers() -> list[str]:
    return sorted(_REGISTRY)


def get_provider_class(name: str) -> type[GpuProvider]:
    cls = _REGISTRY.get(name.strip().lower())
    if cls is None:
        raise GpuProviderError(
            f"Unknown GPU provider '{name}'. Supported: {', '.join(supported_providers())}."
        )
    return cls


def create_provider(provider_name: str, *, cloud_provider_record=None) -> GpuProvider:
    """Instantiate a fully-credentialed driver for ``provider_name``."""
    name = provider_name.strip().lower()
    cls = get_provider_class(name)
    creds = (
        _credentials_from_record(cloud_provider_record)
        if cloud_provider_record is not None
        else _credentials_from_settings(name)
    )
    _inject_worker_image(creds)
    return cls(creds)


def _inject_worker_image(creds: ProviderCredentials) -> None:
    settings = get_settings()
    creds.extra.setdefault(
        "worker_image",
        getattr(settings, "gpu_worker_docker_image", "") or "kaithi-training-worker:latest",
    )


def _credentials_from_record(record) -> ProviderCredentials:
    creds_json: dict = {}
    if record.encrypted_credentials:
        decrypted = decrypt_secret(record.encrypted_credentials)
        if decrypted:
            try:
                creds_json = json.loads(decrypted)
            except json.JSONDecodeError:
                creds_json = {"api_token": decrypted}

    config_json: dict = {}
    if record.configuration:
        try:
            config_json = json.loads(record.configuration)
        except json.JSONDecodeError:
            config_json = {}

    name = record.provider_name.lower()
    if name == "aws":
        return ProviderCredentials(
            provider_name=name,
            access_key=creds_json.get("access_key") or creds_json.get("aws_access_key_id"),
            secret_key=creds_json.get("secret_key") or creds_json.get("aws_secret_access_key"),
            region=config_json.get("region") or creds_json.get("region"),
            extra={
                "ami_id": config_json.get("ami_id", ""),
                "cpu_ami_id": config_json.get("cpu_ami_id", ""),
                "subnet_id": config_json.get("subnet_id", ""),
                "security_group_id": config_json.get("security_group_id", ""),
                "key_name": config_json.get("key_name", ""),
                "iam_instance_profile": config_json.get("iam_instance_profile", ""),
                "ssh_username": config_json.get("ssh_username", "ubuntu"),
                "ssh_private_key": creds_json.get("ssh_private_key", ""),
            },
        )
    if name == "digitalocean":
        return ProviderCredentials(
            provider_name=name,
            api_token=creds_json.get("api_token") or creds_json.get("do_token"),
            region=config_json.get("region"),
            extra={
                "ssh_key_id": config_json.get("ssh_key_id", ""),
                "image": config_json.get("image", "ubuntu-22-04-x64"),
                "ssh_username": config_json.get("ssh_username", "root"),
                "ssh_private_key": creds_json.get("ssh_private_key", ""),
            },
        )
    if name == "runpod":
        return ProviderCredentials(
            provider_name=name,
            api_token=creds_json.get("api_key") or creds_json.get("api_token"),
            extra={"template_id": config_json.get("template_id", "")},
        )
    if name == "google_cloud":
        return ProviderCredentials(
            provider_name=name,
            region=config_json.get("region") or creds_json.get("region"),
            extra={
                "project_id": config_json.get("project_id", "") or creds_json.get("project_id", ""),
                "zone": config_json.get("zone", ""),
                "network": config_json.get("network", "global/networks/default"),
                "subnetwork": config_json.get("subnetwork", ""),
                "image": config_json.get(
                    "image",
                    "projects/ubuntu-os-cloud/global/images/family/ubuntu-2204-lts",
                ),
                "ssh_username": config_json.get("ssh_username", "ubuntu"),
                "service_account_json": creds_json.get("service_account_json", ""),
                "ssh_private_key": creds_json.get("ssh_private_key", ""),
            },
        )
    return ProviderCredentials(provider_name=name)


def _credentials_from_settings(name: str) -> ProviderCredentials:
    s = get_settings()
    if name == "aws":
        return ProviderCredentials(
            provider_name=name,
            access_key=s.aws_access_key_id,
            secret_key=s.aws_secret_access_key,
            region=s.aws_region,
            extra={
                "ami_id": s.aws_gpu_ami_id,
                "cpu_ami_id": getattr(s, "aws_cpu_ami_id", "") or "",
                "subnet_id": s.aws_subnet_id,
                "security_group_id": s.aws_security_group_id,
                "key_name": s.aws_key_name,
                "iam_instance_profile": s.aws_iam_instance_profile,
                "ssh_username": s.aws_ssh_username or "ubuntu",
                "ssh_private_key": s.aws_ssh_private_key,
            },
        )
    if name == "digitalocean":
        return ProviderCredentials(
            provider_name=name,
            api_token=s.do_token,
            region=s.do_region,
            extra={
                "ssh_key_id": s.do_ssh_key_id,
                "image": s.do_gpu_image or "ubuntu-22-04-x64",
                "ssh_username": s.do_ssh_username or "root",
                "ssh_private_key": s.do_ssh_private_key,
            },
        )
    if name == "runpod":
        return ProviderCredentials(
            provider_name=name,
            api_token=getattr(s, "runpod_api_key", ""),
            extra={"template_id": getattr(s, "runpod_template_id", "")},
        )
    if name == "google_cloud":
        return ProviderCredentials(
            provider_name=name,
            region=s.gcp_region,
            extra={
                "project_id": s.gcp_project_id,
                "zone": s.gcp_zone,
                "network": s.gcp_network or "global/networks/default",
                "subnetwork": s.gcp_subnetwork,
                "image": s.gcp_image,
                "ssh_username": s.gcp_ssh_username or "ubuntu",
                "service_account_json": s.gcp_service_account_json,
                "ssh_private_key": s.gcp_ssh_private_key,
            },
        )
    return ProviderCredentials(provider_name=name)


def is_provider_configured(
    provider_name: str,
    settings=None,
    *,
    encrypted_credentials: str | None = None,
    configuration_raw: str | None = None,
) -> bool:
    """Return True when provider credentials are present.

    Prefer DB-stored credentials when ``encrypted_credentials`` is supplied;
    otherwise fall back to environment settings (legacy/dev).
    """
    if encrypted_credentials is not None or configuration_raw is not None:
        return provider_record_is_configured(
            provider_name,
            encrypted_credentials=encrypted_credentials,
            configuration_raw=configuration_raw,
        )

    s = settings or get_settings()
    name = provider_name.strip().lower()
    if name == "digitalocean":
        return bool((s.do_token or "").strip())
    if name == "aws":
        return bool((s.aws_access_key_id or "").strip() and (s.aws_secret_access_key or "").strip())
    if name == "runpod":
        return bool((getattr(s, "runpod_api_key", "") or "").strip())
    if name == "google_cloud":
        return bool(
            (getattr(s, "gcp_service_account_json", "") or "").strip()
            and (getattr(s, "gcp_project_id", "") or "").strip()
        )
    return False
