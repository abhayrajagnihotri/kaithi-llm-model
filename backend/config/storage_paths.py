"""Configurable object-storage path prefixes."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class StoragePathSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    folder_uploads: str = Field(
        default="kaithi-datasets/uploads", alias="STORAGE_FOLDER_UPLOADS"
    )
    folder_processed: str = Field(
        default="kaithi-datasets/processed", alias="STORAGE_FOLDER_PROCESSED"
    )
    folder_training_ready: str = Field(
        default="kaithi-datasets/training-ready", alias="STORAGE_FOLDER_TRAINING_READY"
    )
    folder_failed: str = Field(
        default="kaithi-datasets/failed", alias="STORAGE_FOLDER_FAILED"
    )
    folder_processed_datasets: str = Field(
        default="kaithi-datasets/processed/datasets",
        alias="STORAGE_FOLDER_PROCESSED_DATASETS",
    )
    folder_processed_ocr: str = Field(
        default="kaithi-datasets/processed/ocr",
        alias="STORAGE_FOLDER_PROCESSED_OCR",
    )
    folder_processed_json: str = Field(
        default="kaithi-datasets/processed/json",
        alias="STORAGE_FOLDER_PROCESSED_JSON",
    )
    folder_processed_jsonl: str = Field(
        default="kaithi-datasets/processed/jsonl",
        alias="STORAGE_FOLDER_PROCESSED_JSONL",
    )
    folder_processed_images: str = Field(
        default="kaithi-datasets/processed/images",
        alias="STORAGE_FOLDER_PROCESSED_IMAGES",
    )
    folder_processed_extracted: str = Field(
        default="kaithi-datasets/processed/extracted",
        alias="STORAGE_FOLDER_PROCESSED_EXTRACTED",
    )
    folder_models: str = Field(default="kaithi-models", alias="STORAGE_FOLDER_MODELS")
    folder_base_models: str = Field(
        default="kaithi-models/base_models", alias="STORAGE_FOLDER_BASE_MODELS"
    )
    folder_checkpoints: str = Field(
        default="kaithi-models/checkpoints", alias="STORAGE_FOLDER_CHECKPOINTS"
    )
    folder_deployed: str = Field(
        default="kaithi-models/deployed", alias="STORAGE_FOLDER_DEPLOYED"
    )


@lru_cache
def get_storage_paths() -> StoragePathSettings:
    return StoragePathSettings()
