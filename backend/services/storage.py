"""Object storage — DigitalOcean Spaces (S3-compatible) and local fallback."""

from __future__ import annotations

import logging
import re
import uuid
from abc import ABC, abstractmethod
from pathlib import Path

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError

from backend.config.settings import Settings, get_settings

logger = logging.getLogger(__name__)

FOLDER_UPLOADS = "kaithi-datasets/uploads"
FOLDER_PROCESSED = "kaithi-datasets/processed"
FOLDER_TRAINING_READY = "kaithi-datasets/training-ready"
FOLDER_FAILED = "kaithi-datasets/failed"
TRAINING_DATA_FILENAME = "training_data.jsonl"

_SAFE_FILENAME = re.compile(r"[^a-zA-Z0-9._-]")


class StorageError(Exception):
    """Raised when a storage operation fails."""


class StorageService(ABC):
    provider_name: str = "local"

    @abstractmethod
    def upload(
        self,
        *,
        data: bytes,
        filename: str,
        content_type: str,
        folder: str,
    ) -> tuple[str, str]:
        """Upload bytes; return (file_url, file_path)."""

    @abstractmethod
    def delete(self, file_path: str) -> None:
        ...

    @abstractmethod
    def move(self, source_path: str, dest_folder: str, filename: str) -> tuple[str, str]:
        """Move object to new folder; return (url, new_path)."""

    @abstractmethod
    def download(self, file_path: str) -> bytes:
        ...

    @abstractmethod
    def get_file_url(self, file_path: str) -> str:
        ...

    @abstractmethod
    def exists(self, file_path: str) -> bool:
        ...


def generate_unique_filename(original: str) -> str:
    """Sanitize and uniquify an upload filename."""
    base = Path(original).name or "upload.bin"
    safe = _SAFE_FILENAME.sub("_", base).strip("._") or "upload.bin"
    return f"{uuid.uuid4().hex}_{safe}"


class LocalStorageService(StorageService):
    """Filesystem storage for local development."""

    provider_name = "local"

    def __init__(self, root: str) -> None:
        self._root = Path(root)
        self._root.mkdir(parents=True, exist_ok=True)

    def _absolute_path(self, file_path: str) -> Path:
        return self._root / file_path

    def _path_for(self, folder: str, filename: str) -> Path:
        path = self._root / folder / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def get_file_url(self, file_path: str) -> str:
        path = self._absolute_path(file_path)
        return f"file://{path.resolve()}"

    def exists(self, file_path: str) -> bool:
        return self._absolute_path(file_path).is_file()

    def upload(
        self,
        *,
        data: bytes,
        filename: str,
        content_type: str,
        folder: str,
    ) -> tuple[str, str]:
        safe_name = generate_unique_filename(filename)
        file_path = f"{folder}/{safe_name}"
        path = self._path_for(folder, safe_name)
        try:
            path.write_bytes(data)
        except OSError as exc:
            raise StorageError(f"Local upload failed: {exc}") from exc
        url = self.get_file_url(file_path)
        logger.info("Local storage upload → %s (%d bytes)", file_path, len(data))
        return url, file_path

    def delete(self, file_path: str) -> None:
        path = self._absolute_path(file_path)
        if not path.is_file():
            return
        try:
            path.unlink()
        except OSError as exc:
            raise StorageError(f"Local delete failed: {exc}") from exc

    def move(self, source_path: str, dest_folder: str, filename: str) -> tuple[str, str]:
        src = self._absolute_path(source_path)
        if not src.is_file():
            raise StorageError(f"Missing local object: {source_path}")
        data = src.read_bytes()
        src.unlink()
        return self.upload(
            data=data,
            filename=filename,
            content_type="application/octet-stream",
            folder=dest_folder,
        )

    def download(self, file_path: str) -> bytes:
        path = self._absolute_path(file_path)
        if not path.is_file():
            raise StorageError(f"File not found: {file_path}")
        try:
            return path.read_bytes()
        except OSError as exc:
            raise StorageError(f"Local read failed: {exc}") from exc


class SpacesStorageService(StorageService):
    """DigitalOcean Spaces via boto3 S3 API."""

    provider_name = "spaces"

    def __init__(self, settings: Settings) -> None:
        self._bucket = settings.resolved_spaces_bucket
        self._cdn_base = settings.resolved_spaces_cdn_base_url.rstrip("/")
        self._endpoint = settings.resolved_spaces_endpoint.rstrip("/")
        try:
            self._client = boto3.client(
                "s3",
                region_name=settings.resolved_spaces_region,
                endpoint_url=settings.resolved_spaces_endpoint,
                aws_access_key_id=settings.resolved_spaces_key,
                aws_secret_access_key=settings.resolved_spaces_secret,
                config=Config(signature_version="s3v4"),
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"Failed to initialize Spaces client: {exc}") from exc

    def get_file_url(self, file_path: str) -> str:
        if self._cdn_base:
            return f"{self._cdn_base}/{file_path}"
        return f"{self._endpoint}/{self._bucket}/{file_path}"

    def exists(self, file_path: str) -> bool:
        try:
            self._client.head_object(Bucket=self._bucket, Key=file_path)
            return True
        except ClientError:
            return False

    def upload(
        self,
        *,
        data: bytes,
        filename: str,
        content_type: str,
        folder: str,
    ) -> tuple[str, str]:
        safe_name = generate_unique_filename(filename)
        file_path = f"{folder}/{safe_name}"
        try:
            self._client.put_object(
                Bucket=self._bucket,
                Key=file_path,
                Body=data,
                ContentType=content_type,
                ACL="private",
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"Spaces upload failed: {exc}") from exc
        url = self.get_file_url(file_path)
        logger.info("Spaces upload → %s (%d bytes)", file_path, len(data))
        return url, file_path

    def delete(self, file_path: str) -> None:
        try:
            self._client.delete_object(Bucket=self._bucket, Key=file_path)
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"Spaces delete failed for {file_path}: {exc}") from exc

    def move(self, source_path: str, dest_folder: str, filename: str) -> tuple[str, str]:
        data = self.download(source_path)
        self.delete(source_path)
        return self.upload(
            data=data,
            filename=filename,
            content_type="application/octet-stream",
            folder=dest_folder,
        )

    def download(self, file_path: str) -> bytes:
        try:
            response = self._client.get_object(Bucket=self._bucket, Key=file_path)
            return response["Body"].read()
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in {"404", "NoSuchKey", "NotFound"}:
                raise StorageError(f"File not found: {file_path}") from exc
            raise StorageError(f"Spaces download failed: {exc}") from exc
        except BotoCoreError as exc:
            raise StorageError(f"Spaces download failed: {exc}") from exc


_storage_singleton: StorageService | None = None


def get_storage_service() -> StorageService:
    global _storage_singleton
    if _storage_singleton is not None:
        return _storage_singleton

    settings = get_settings()
    if settings.storage_backend == "spaces":
        if not settings.resolved_spaces_key or not settings.resolved_spaces_secret:
            raise StorageError(
                "DO_SPACES_KEY and DO_SPACES_SECRET are required when STORAGE_BACKEND=spaces."
            )
        _storage_singleton = SpacesStorageService(settings)
    else:
        _storage_singleton = LocalStorageService(settings.local_storage_root)
    return _storage_singleton


def reset_storage_service() -> None:
    """Clear cached storage client (used in tests)."""
    global _storage_singleton
    _storage_singleton = None


def upload_file(
    *,
    data: bytes,
    filename: str,
    content_type: str,
    folder: str,
) -> tuple[str, str, str]:
    """Upload a file; return (file_url, file_path, storage_provider)."""
    storage = get_storage_service()
    file_url, file_path = storage.upload(
        data=data,
        filename=filename,
        content_type=content_type,
        folder=folder,
    )
    return file_url, file_path, storage.provider_name


def delete_file(file_path: str) -> None:
    get_storage_service().delete(file_path)


def get_file_url(file_path: str) -> str:
    return get_storage_service().get_file_url(file_path)
