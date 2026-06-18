"""Application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/kaithi_ai",
        alias="DATABASE_URL",
    )

    # Auth (shared with Next.js JWT sessions)
    auth_secret: str = Field(default="change-me-in-production", alias="AUTH_SECRET")

    # Upload limits
    max_upload_size_mb: int = Field(default=20, alias="MAX_UPLOAD_SIZE_MB")

    # Dataset processing pipeline
    min_quality_score: int = Field(default=70, alias="MIN_QUALITY_SCORE")

    # DigitalOcean Spaces — primary env names (DO_SPACES_*)
    do_spaces_key: str = Field(default="", alias="DO_SPACES_KEY")
    do_spaces_secret: str = Field(default="", alias="DO_SPACES_SECRET")
    do_spaces_bucket: str = Field(default="eduyogi", alias="DO_SPACES_BUCKET")
    do_spaces_region: str = Field(default="sfo3", alias="DO_SPACES_REGION")
    do_spaces_endpoint: str = Field(
        default="https://sfo3.digitaloceanspaces.com",
        alias="DO_SPACES_ENDPOINT",
    )
    do_spaces_cdn_base_url: str = Field(default="", alias="DO_SPACES_CDN_BASE_URL")

    # Legacy aliases (backward compatible)
    spaces_key: str = Field(default="", alias="SPACES_KEY")
    spaces_secret: str = Field(default="", alias="SPACES_SECRET")
    spaces_bucket: str = Field(default="", alias="SPACES_BUCKET")
    spaces_region: str = Field(default="", alias="SPACES_REGION")
    spaces_endpoint: str = Field(default="", alias="SPACES_ENDPOINT")
    spaces_cdn_base_url: str = Field(default="", alias="SPACES_CDN_BASE_URL")

    # Celery / Redis
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    celery_broker_url: str = Field(default="", alias="CELERY_BROKER_URL")
    celery_result_backend: str = Field(default="", alias="CELERY_RESULT_BACKEND")

    # Training automation
    training_threshold: int = Field(default=500, alias="TRAINING_THRESHOLD")
    min_validation_score: float = Field(default=85.0, alias="MIN_VALIDATION_SCORE")
    training_enabled: bool = Field(default=False, alias="TRAINING_ENABLED")
    model_name: str = Field(default="kaithi-hindi-llama", alias="MODEL_NAME")
    model_version: str = Field(default="1.0.0", alias="MODEL_VERSION")
    training_simulation: bool = Field(default=True, alias="TRAINING_SIMULATION")
    training_output_root: str = Field(default="./data/training", alias="TRAINING_OUTPUT_ROOT")
    training_validation_split: float = Field(default=0.1, alias="TRAINING_VALIDATION_SPLIT")
    training_beat_interval_seconds: int = Field(default=3600, alias="TRAINING_BEAT_INTERVAL_SECONDS")

    # Fine-tuning defaults (overridable per job via POST /training/start)
    base_model_name: str = Field(
        default="TinyLlama/TinyLlama-1.1B-Chat-v1.0", alias="BASE_MODEL_NAME"
    )
    training_epochs: int = Field(default=3, alias="TRAINING_EPOCHS")
    training_batch_size: int = Field(default=4, alias="TRAINING_BATCH_SIZE")
    training_learning_rate: float = Field(default=0.0002, alias="TRAINING_LEARNING_RATE")
    training_max_seq_length: int = Field(default=512, alias="TRAINING_MAX_SEQ_LENGTH")
    lora_rank: int = Field(default=8, alias="LORA_RANK")
    lora_alpha: int = Field(default=16, alias="LORA_ALPHA")
    lora_dropout: float = Field(default=0.05, alias="LORA_DROPOUT")
    use_qlora: bool = Field(default=True, alias="USE_QLORA")
    training_gradient_accumulation_steps: int = Field(
        default=4, alias="TRAINING_GRADIENT_ACCUMULATION_STEPS"
    )
    gpu_worker_poll_seconds: int = Field(default=30, alias="GPU_WORKER_POLL_SECONDS")

    # Production inference
    inference_simulation: bool = Field(default=True, alias="INFERENCE_SIMULATION")

    # Rate limiting
    rate_limit_enabled: bool = Field(default=True, alias="RATE_LIMIT_ENABLED")
    rate_limit_requests: int = Field(default=120, alias="RATE_LIMIT_REQUESTS")
    rate_limit_window_seconds: int = Field(default=60, alias="RATE_LIMIT_WINDOW_SECONDS")

    # CORS — include your VPS IP/domain with protocol, e.g. http://203.0.113.10
    cors_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000,http://localhost,http://127.0.0.1",
        alias="CORS_ORIGINS",
    )

    # Storage mode: spaces | local (local for dev without DO credentials)
    storage_backend: str = Field(default="local", alias="STORAGE_BACKEND")
    local_storage_root: str = Field(default="./data/storage", alias="LOCAL_STORAGE_ROOT")

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def broker_url(self) -> str:
        return self.celery_broker_url or self.redis_url

    @property
    def result_backend(self) -> str:
        return self.celery_result_backend or self.redis_url

    @property
    def sqlalchemy_url(self) -> str:
        url = self.database_url
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url

    @property
    def resolved_spaces_key(self) -> str:
        return self.do_spaces_key or self.spaces_key

    @property
    def resolved_spaces_secret(self) -> str:
        return self.do_spaces_secret or self.spaces_secret

    @property
    def resolved_spaces_bucket(self) -> str:
        return self.do_spaces_bucket or self.spaces_bucket or "kaithi-datasets"

    @property
    def resolved_spaces_region(self) -> str:
        return self.do_spaces_region or self.spaces_region or "nyc3"

    @property
    def resolved_spaces_endpoint(self) -> str:
        return self.do_spaces_endpoint or self.spaces_endpoint or "https://nyc3.digitaloceanspaces.com"

    @property
    def resolved_spaces_cdn_base_url(self) -> str:
        return self.do_spaces_cdn_base_url or self.spaces_cdn_base_url

    @field_validator(
        "auth_secret",
        "do_spaces_key",
        "do_spaces_secret",
        "do_spaces_bucket",
        "do_spaces_endpoint",
        "do_spaces_cdn_base_url",
        "spaces_key",
        "spaces_secret",
        mode="before",
    )
    @classmethod
    def strip_env_quotes(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().strip('"').strip("'")
        return value

    @field_validator("storage_backend")
    @classmethod
    def normalize_storage_backend(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("cors_origins")
    @classmethod
    def normalize_cors_origins(cls, value: str) -> str:
        return value.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
        app_url = __import__("os").getenv("NEXT_PUBLIC_APP_URL")
        if app_url and app_url not in origins:
            origins.append(app_url)
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
