"""GPU provider factory — resolves provider from DB credentials or env."""

from __future__ import annotations

import json
from functools import lru_cache

from backend.config.settings import get_settings
from backend.services.gpu.aws_provider import AwsGpuProvider
from backend.services.gpu.base_provider import BaseGpuProvider, ProviderCredentials
from backend.services.gpu.digitalocean_provider import DigitalOceanGpuProvider
from backend.services.gpu.local_provider import LocalGpuProvider
from backend.services.gpu.runpod_provider import RunPodGpuProvider
from backend.services.credential_encryption import decrypt_secret

_PROVIDERS: dict[str, type[BaseGpuProvider]] = {
    "local": LocalGpuProvider,
    "aws": AwsGpuProvider,
    "digitalocean": DigitalOceanGpuProvider,
    "runpod": RunPodGpuProvider,
}


def get_provider_class(name: str) -> type[BaseGpuProvider]:
    provider_cls = _PROVIDERS.get(name.strip().lower())
    if provider_cls is None:
        raise ValueError(
            f"Unknown GPU provider '{name}'. Supported: {', '.join(sorted(_PROVIDERS))}."
        )
    return provider_cls


def credentials_from_cloud_provider(record) -> ProviderCredentials:
    """Build ProviderCredentials from a CloudProvider ORM record."""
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
            extra={
                "template_id": config_json.get("template_id", ""),
            },
        )
    return ProviderCredentials(provider_name=name)


def create_provider(
    provider_name: str,
    *,
    cloud_provider_record=None,
) -> BaseGpuProvider:
    """Instantiate a provider with DB credentials or env fallback."""
    name = provider_name.strip().lower()
    provider_cls = get_provider_class(name)
    if cloud_provider_record is not None:
        creds = credentials_from_cloud_provider(cloud_provider_record)
        return provider_cls(credentials=creds)
    return provider_cls()


@lru_cache
def get_default_provider() -> BaseGpuProvider:
    settings = get_settings()
    return create_provider(settings.gpu_provider)


def reset_provider_cache() -> None:
    get_default_provider.cache_clear()


def is_provider_configured(provider_name: str, settings=None) -> bool:
    if settings is None:
        settings = get_settings()
    name = provider_name.strip().lower()
    if name == "local":
        return True
    if name == "digitalocean":
        return bool(settings.do_token.strip())
    if name == "aws":
        return bool(settings.aws_access_key_id.strip() and settings.aws_secret_access_key.strip())
    if name == "runpod":
        return bool(getattr(settings, "runpod_api_key", "").strip())
    return False


def get_provider_info() -> dict[str, str | bool]:
    settings = get_settings()
    name = settings.gpu_provider.strip().lower()
    if name not in _PROVIDERS:
        return {"provider": name, "configured": False}
    return {"provider": name, "configured": is_provider_configured(name, settings)}
