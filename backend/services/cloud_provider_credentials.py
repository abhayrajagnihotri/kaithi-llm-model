"""Validation and merge helpers for admin-saved cloud GPU credentials."""

from __future__ import annotations

import json
from typing import Any

from backend.services.credential_encryption import decrypt_secret

# Secret fields: blank on update keeps the previously saved value.
_SECRET_FIELDS = frozenset(
    {
        "api_token",
        "do_token",
        "api_key",
        "access_key",
        "secret_key",
        "ssh_private_key",
        "service_account_json",
    }
)

_PROVIDER_REQUIRED: dict[str, dict[str, set[str]]] = {
    "digitalocean": {
        "credentials": {"api_token", "ssh_private_key"},
        "configuration": {"ssh_key_id", "region"},
    },
    "aws": {
        "credentials": {"access_key", "secret_key", "ssh_private_key"},
        "configuration": {
            "region",
            "ami_id",
            "subnet_id",
            "security_group_id",
            "key_name",
        },
    },
    "runpod": {
        "credentials": {"api_key"},
        "configuration": set(),
    },
    "google_cloud": {
        "credentials": {"service_account_json", "ssh_private_key"},
        "configuration": {"project_id", "region", "zone"},
    },
    "local": {
        "credentials": set(),
        "configuration": set(),
    },
}


def decrypt_credentials_blob(encrypted: str | None) -> dict[str, str]:
    if not encrypted:
        return {}
    decrypted = decrypt_secret(encrypted)
    if not decrypted:
        return {}
    try:
        parsed = json.loads(decrypted)
        if isinstance(parsed, dict):
            return {str(k): str(v) for k, v in parsed.items() if v is not None}
    except json.JSONDecodeError:
        return {"api_token": decrypted}
    return {}


def parse_configuration_blob(raw: str | None) -> dict[str, str]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return {str(k): str(v) for k, v in parsed.items() if v is not None}
    except json.JSONDecodeError:
        return {}
    return {}


def merge_provider_payload(
    *,
    provider_name: str,
    existing_credentials: dict[str, str],
    existing_configuration: dict[str, str],
    incoming_credentials: dict[str, str],
    incoming_configuration: dict[str, str] | None,
) -> tuple[dict[str, str], dict[str, str]]:
    name = provider_name.strip().lower()
    merged_credentials = dict(existing_credentials)
    for key, value in incoming_credentials.items():
        cleaned = (value or "").strip()
        if cleaned:
            merged_credentials[key] = cleaned
        elif key in _SECRET_FIELDS and key in existing_credentials:
            continue
        elif cleaned == "" and key not in _SECRET_FIELDS:
            merged_credentials.pop(key, None)

    merged_configuration = dict(existing_configuration)
    if incoming_configuration is not None:
        for key, value in incoming_configuration.items():
            cleaned = (value or "").strip()
            if cleaned:
                merged_configuration[key] = cleaned
            else:
                merged_configuration.pop(key, None)

    if name == "digitalocean":
        merged_configuration.setdefault("region", "nyc3")
        merged_configuration.setdefault("image", "ubuntu-22-04-x64")
        merged_configuration.setdefault("ssh_username", "root")
    if name == "aws":
        merged_configuration.setdefault("region", "us-east-1")
        merged_configuration.setdefault("ssh_username", "ubuntu")
    if name == "google_cloud":
        merged_configuration.setdefault("region", "us-central1")
        merged_configuration.setdefault("zone", "us-central1-a")
        merged_configuration.setdefault("ssh_username", "ubuntu")
        merged_configuration.setdefault("network", "global/networks/default")
        merged_configuration.setdefault(
            "image",
            "projects/ubuntu-os-cloud/global/images/family/ubuntu-2204-lts",
        )

    return merged_credentials, merged_configuration


def validate_provider_payload(
    provider_name: str,
    credentials: dict[str, str],
    configuration: dict[str, str],
) -> None:
    name = provider_name.strip().lower()
    rules = _PROVIDER_REQUIRED.get(name)
    if rules is None:
        raise ValueError(f"Unknown provider: {provider_name}")

    missing: list[str] = []
    for field in rules["credentials"]:
        if not (credentials.get(field) or "").strip():
            missing.append(field)
    for field in rules["configuration"]:
        if not (configuration.get(field) or "").strip():
            missing.append(field)

    if missing:
        raise ValueError(
            f"Missing required {name} fields: {', '.join(sorted(missing))}. "
            "Fill all fields in the admin GPU page and save again."
        )


def provider_record_is_configured(
    provider_name: str,
    *,
    encrypted_credentials: str | None,
    configuration_raw: str | None,
) -> bool:
    name = provider_name.strip().lower()
    if name == "local":
        return True
    credentials = decrypt_credentials_blob(encrypted_credentials)
    configuration = parse_configuration_blob(configuration_raw)
    try:
        validate_provider_payload(name, credentials, configuration)
        return True
    except ValueError:
        return False
