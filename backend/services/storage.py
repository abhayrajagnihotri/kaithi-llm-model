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
# Train/validation/test splits produced by the dataset generator.
FOLDER_PROCESSED_DATASETS = "kaithi-datasets/processed/datasets"
FOLDER_MODELS = "kaithi-models"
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

    def check_connection(self) -> None:
        """Verify storage is reachable; no-op for local filesystem."""


def generate_unique_filename(original: str) -> str:
    """Sanitize and uniquify an upload filename."""
    base = Path(original).name or "upload.bin"
    safe = _SAFE_FILENAME.sub("_", base).strip("._") or "upload.bin"
    return f"{uuid.uuid4().hex}_{safe}"


def generate_object_path(folder: str, filename: str) -> str:
    """Build a unique storage object key under *folder*."""
    return f"{folder}/{generate_unique_filename(filename)}"


def _classify_boto_error(exc: Exception, operation: str) -> str:
    """Map boto3 errors to user-safe messages (never includes credentials)."""
    if isinstance(exc, ClientError):
        code = exc.response.get("Error", {}).get("Code", "")
        if code in {"InvalidAccessKeyId", "SignatureDoesNotMatch"}:
            return "Invalid DigitalOcean Spaces credentials."
        if code in {"NoSuchBucket", "NotFound"} and operation == "connection check":
            return "DigitalOcean Spaces bucket not found or inaccessible."
        if code in {"403", "AccessDenied"}:
            return f"Access denied during {operation}. Check bucket permissions."
        if code in {"404", "NoSuchKey"}:
            return f"File not found during {operation}."
    if isinstance(exc, BotoCoreError):
        return f"Network error during {operation}: unable to reach DigitalOcean Spaces."
    return f"Storage {operation} failed."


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

    def check_connection(self) -> None:
        try:
            self._root.mkdir(parents=True, exist_ok=True)
            probe = self._root / ".storage_probe"
            probe.write_bytes(b"ok")
            probe.unlink(missing_ok=True)
        except OSError as exc:
            raise StorageError(f"Local storage root is not writable: {exc}") from exc

    def upload(
        self,
        *,
        data: bytes,
        filename: str,
        content_type: str,
        folder: str,
    ) -> tuple[str, str]:
        file_path = generate_object_path(folder, filename)
        safe_name = Path(file_path).name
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
            raise StorageError(_classify_boto_error(exc, "client initialization")) from exc

    def check_connection(self) -> None:
        try:
            self._client.list_objects_v2(Bucket=self._bucket, MaxKeys=1)
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(_classify_boto_error(exc, "connection check")) from exc

    def get_file_url(self, file_path: str) -> str:
        if self._cdn_base:
            return f"{self._cdn_base}/{file_path}"
        return f"spaces://{self._bucket}/{file_path}"

    def generate_presigned_url(self, file_path: str, *, expires_in: int = 3600) -> str:
        try:
            return self._client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": file_path},
                ExpiresIn=expires_in,
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(_classify_boto_error(exc, "presigned URL generation")) from exc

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
        file_path = generate_object_path(folder, filename)
        try:
            self._client.put_object(
                Bucket=self._bucket,
                Key=file_path,
                Body=data,
                ContentType=content_type,
                ACL="private",
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(_classify_boto_error(exc, "upload")) from exc
        url = self.get_file_url(file_path)
        logger.info("Spaces upload → %s (%d bytes)", file_path, len(data))
        return url, file_path

    def delete(self, file_path: str) -> None:
        try:
            self._client.delete_object(Bucket=self._bucket, Key=file_path)
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(_classify_boto_error(exc, "delete")) from exc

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
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(_classify_boto_error(exc, "download")) from exc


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


def upload_directory(local_dir: str | Path, storage_prefix: str) -> str:
    """Upload all files under *local_dir* preserving relative paths.

    Returns the storage prefix (e.g. ``kaithi-models/kaithi-llm-v1/job_001``).
    """
    root = Path(local_dir)
    if not root.is_dir():
        raise StorageError(f"Checkpoint directory not found: {local_dir}")

    storage = get_storage_service()
    prefix = storage_prefix.strip("/")

    for file_path in sorted(root.rglob("*")):
        if not file_path.is_file():
            continue
        rel = file_path.relative_to(root).as_posix()
        object_key = f"{prefix}/{rel}"
        content_type = "application/octet-stream"
        if file_path.suffix == ".json":
            content_type = "application/json"
        elif file_path.suffix == ".jsonl":
            content_type = "application/x-ndjson"

        if isinstance(storage, LocalStorageService):
            dest = storage._absolute_path(object_key)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(file_path.read_bytes())
        elif isinstance(storage, SpacesStorageService):
            try:
                storage._client.put_object(
                    Bucket=storage._bucket,
                    Key=object_key,
                    Body=file_path.read_bytes(),
                    ContentType=content_type,
                    ACL="private",
                )
            except (BotoCoreError, ClientError) as exc:
                raise StorageError(_classify_boto_error(exc, "upload")) from exc
        else:
            storage.upload(
                data=file_path.read_bytes(),
                filename=rel.replace("/", "__"),
                content_type=content_type,
                folder=prefix,
            )

    logger.info("Uploaded checkpoint directory → %s", prefix)
    return prefix


def delete_file(file_path: str) -> None:
    get_storage_service().delete(file_path)


def get_file_url(file_path: str) -> str:
    return get_storage_service().get_file_url(file_path)


def check_storage_connection() -> None:
    """Verify the configured storage backend is reachable."""
    get_storage_service().check_connection()


def public_storage_reference(*, file_path: str, file_url: str, storage_provider: str) -> str:
    """Return a client-safe storage reference (never exposes private bucket URLs)."""
    if storage_provider == "spaces":
        if file_url.startswith("spaces://") or "digitaloceanspaces.com" in file_url:
            return file_path
    return file_url
