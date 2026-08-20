"""Application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator, model_validator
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

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    # Dataset processing pipeline
    min_quality_score: int = Field(default=70, alias="MIN_QUALITY_SCORE")

    # Object storage — provider-independent S3-compatible config (S3_*)
    storage_provider: str = Field(default="", alias="STORAGE_PROVIDER")
    s3_endpoint: str = Field(default="", alias="S3_ENDPOINT")
    s3_bucket: str = Field(default="", alias="S3_BUCKET")
    s3_access_key: str = Field(default="", alias="S3_ACCESS_KEY")
    s3_secret_key: str = Field(default="", alias="S3_SECRET_KEY")
    s3_region: str = Field(default="", alias="S3_REGION")
    s3_cdn_base_url: str = Field(default="", alias="S3_CDN_BASE_URL")

    # DigitalOcean Spaces — legacy env names (DO_SPACES_*)
    do_spaces_key: str = Field(default="", alias="DO_SPACES_KEY")
    do_spaces_secret: str = Field(default="", alias="DO_SPACES_SECRET")
    do_spaces_bucket: str = Field(default="", alias="DO_SPACES_BUCKET")
    do_spaces_region: str = Field(default="", alias="DO_SPACES_REGION")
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
    model_runtime: str = Field(default="", alias="MODEL_RUNTIME")
    training_simulation: bool = Field(default=True, alias="TRAINING_SIMULATION")
    training_output_root: str = Field(default="./data/training", alias="TRAINING_OUTPUT_ROOT")
    training_validation_split: float = Field(default=0.1, alias="TRAINING_VALIDATION_SPLIT")
    training_beat_interval_seconds: int = Field(default=3600, alias="TRAINING_BEAT_INTERVAL_SECONDS")

    # Fine-tuning defaults (overridable per job via POST /training/start)
    base_model_name: str = Field(
        default="meta-llama/Meta-Llama-3.1-8B-Instruct", alias="BASE_MODEL_NAME"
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

    # GPU cloud orchestration
    # gpu_mode: "cloud" (admin-managed cloud GPU pool) — the default and only
    # supported production mode. "local" is reserved for development.
    gpu_mode: str = Field(default="cloud", alias="GPU_MODE")
    # Comma-separated providers exposed in the admin UI / spawn API.
    supported_providers_raw: str = Field(
        default="aws,digitalocean,google_cloud,runpod", alias="SUPPORTED_PROVIDERS"
    )
    gpu_provider: str = Field(default="local", alias="GPU_PROVIDER")
    gpu_instance_ready_timeout_seconds: int = Field(
        default=600, alias="GPU_INSTANCE_READY_TIMEOUT_SECONDS"
    )
    gpu_worker_docker_image: str = Field(
        default="kaithi-training-worker:latest", alias="GPU_WORKER_DOCKER_IMAGE"
    )
    gpu_terminate_on_complete: bool = Field(default=False, alias="GPU_TERMINATE_ON_COMPLETE")
    gpu_sync_interval_seconds: int = Field(default=300, alias="GPU_SYNC_INTERVAL_SECONDS")
    gpu_health_check_interval_seconds: int = Field(
        default=600, alias="GPU_HEALTH_CHECK_INTERVAL_SECONDS"
    )
    gpu_idle_timeout_hours: int = Field(default=24, alias="GPU_IDLE_TIMEOUT_HOURS")
    gpu_auto_stop_idle: bool = Field(default=False, alias="GPU_AUTO_STOP_IDLE")
    gpu_auto_destroy_idle: bool = Field(default=False, alias="GPU_AUTO_DESTROY_IDLE")
    gpu_operation_max_retries: int = Field(default=3, alias="GPU_OPERATION_MAX_RETRIES")
    training_cleanup_policy: str = Field(default="KEEP", alias="TRAINING_CLEANUP_POLICY")
    training_max_retries: int = Field(default=3, alias="TRAINING_MAX_RETRIES")
    training_checkpoint_frequency: int = Field(default=100, alias="TRAINING_CHECKPOINT_FREQUENCY")

    @property
    def supported_providers(self) -> list[str]:
        return [p.strip().lower() for p in self.supported_providers_raw.split(",") if p.strip()]

    # DigitalOcean GPU
    do_token: str = Field(default="", alias="DO_TOKEN")
    do_region: str = Field(default="nyc3", alias="DO_REGION")
    do_gpu_size: str = Field(default="gpu-h100x1-80gb", alias="DO_GPU_SIZE")
    do_ssh_key_id: str = Field(default="", alias="DO_SSH_KEY_ID")
    do_gpu_image: str = Field(default="ubuntu-22-04-x64", alias="DO_GPU_IMAGE")
    do_gpu_droplet_name: str = Field(default="kaithi-gpu-worker", alias="DO_GPU_DROPLET_NAME")

    # AWS GPU
    aws_access_key_id: str = Field(default="", alias="AWS_ACCESS_KEY_ID")
    aws_secret_access_key: str = Field(default="", alias="AWS_SECRET_ACCESS_KEY")
    aws_region: str = Field(default="us-east-1", alias="AWS_REGION")
    aws_gpu_instance_type: str = Field(default="g5.xlarge", alias="AWS_GPU_INSTANCE_TYPE")
    aws_gpu_ami_id: str = Field(default="", alias="AWS_GPU_AMI_ID")
    aws_gpu_instance_name: str = Field(default="kaithi-gpu-worker", alias="AWS_GPU_INSTANCE_NAME")
    aws_subnet_id: str = Field(default="", alias="AWS_SUBNET_ID")
    aws_security_group_id: str = Field(default="", alias="AWS_SECURITY_GROUP_ID")
    aws_key_name: str = Field(default="", alias="AWS_KEY_NAME")
    aws_iam_instance_profile: str = Field(default="", alias="AWS_IAM_INSTANCE_PROFILE")
    aws_ssh_username: str = Field(default="ubuntu", alias="AWS_SSH_USERNAME")
    aws_ssh_private_key: str = Field(default="", alias="AWS_SSH_PRIVATE_KEY")

    # RunPod GPU
    runpod_api_key: str = Field(default="", alias="RUNPOD_API_KEY")
    runpod_template_id: str = Field(default="", alias="RUNPOD_TEMPLATE_ID")

    # Google Cloud GPU
    gcp_project_id: str = Field(default="", alias="GCP_PROJECT_ID")
    gcp_service_account_json: str = Field(default="", alias="GCP_SERVICE_ACCOUNT_JSON")
    gcp_region: str = Field(default="us-central1", alias="GCP_REGION")
    gcp_zone: str = Field(default="us-central1-a", alias="GCP_ZONE")
    gcp_network: str = Field(default="global/networks/default", alias="GCP_NETWORK")
    gcp_subnetwork: str = Field(default="", alias="GCP_SUBNETWORK")
    gcp_image: str = Field(
        default="projects/ubuntu-os-cloud/global/images/family/ubuntu-2204-lts",
        alias="GCP_IMAGE",
    )
    gcp_ssh_username: str = Field(default="ubuntu", alias="GCP_SSH_USERNAME")
    gcp_ssh_private_key: str = Field(default="", alias="GCP_SSH_PRIVATE_KEY")

    # DigitalOcean SSH (for remote GPU verification)
    do_ssh_username: str = Field(default="root", alias="DO_SSH_USERNAME")
    do_ssh_private_key: str = Field(default="", alias="DO_SSH_PRIVATE_KEY")

    # Production inference
    inference_simulation: bool = Field(default=True, alias="INFERENCE_SIMULATION")
    model_cache_root: str = Field(default="./data/models", alias="MODEL_CACHE_ROOT")
    huggingface_token: str = Field(default="", alias="HUGGINGFACE_TOKEN")
    credential_encryption_key: str = Field(default="", alias="CREDENTIAL_ENCRYPTION_KEY")

    @property
    def resolved_huggingface_token(self) -> str:
        """Non-empty Hugging Face token from settings or standard HF env vars."""
        import os

        for candidate in (
            self.huggingface_token,
            os.environ.get("HUGGINGFACE_TOKEN"),
            os.environ.get("HF_TOKEN"),
            os.environ.get("HUGGINGFACE_HUB_TOKEN"),
        ):
            if candidate and str(candidate).strip():
                return str(candidate).strip()
        return ""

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

    @model_validator(mode="after")
    def apply_model_runtime(self) -> "Settings":
        runtime = self.model_runtime.strip().lower()
        if runtime == "real":
            object.__setattr__(self, "inference_simulation", False)
            object.__setattr__(self, "training_simulation", False)
        elif runtime == "simulation":
            object.__setattr__(self, "inference_simulation", True)
            object.__setattr__(self, "training_simulation", True)
        return self

    @property
    def is_production_runtime(self) -> bool:
        return not self.inference_simulation and not self.training_simulation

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
    def resolved_s3_access_key(self) -> str:
        return self.s3_access_key or self.do_spaces_key or self.spaces_key

    @property
    def resolved_s3_secret_key(self) -> str:
        return self.s3_secret_key or self.do_spaces_secret or self.spaces_secret

    @property
    def resolved_s3_bucket(self) -> str:
        return (
            self.s3_bucket
            or self.do_spaces_bucket
            or self.spaces_bucket
            or "kaithi-datasets"
        )

    @property
    def resolved_s3_region(self) -> str:
        return self.s3_region or self.do_spaces_region or self.spaces_region or "nyc3"

    @property
    def resolved_s3_endpoint(self) -> str:
        return (
            self.s3_endpoint
            or self.do_spaces_endpoint
            or self.spaces_endpoint
            or "https://nyc3.digitaloceanspaces.com"
        )

    @property
    def resolved_s3_cdn_base_url(self) -> str:
        return self.s3_cdn_base_url or self.do_spaces_cdn_base_url or self.spaces_cdn_base_url

    @property
    def resolved_storage_provider(self) -> str:
        if self.storage_provider:
            return self.storage_provider.strip().lower()
        if self.storage_backend in {"spaces", "s3"}:
            return "s3"
        return self.storage_backend

    @property
    def resolved_storage_backend(self) -> str:
        """Normalize storage backend: local | s3 (S3-compatible object storage)."""
        backend = self.storage_backend.strip().lower()
        if backend in {"spaces", "s3"}:
            return "s3"
        if self.storage_provider.strip().lower() == "s3":
            return "s3"
        return backend

    # Backward-compatible aliases
    @property
    def resolved_spaces_key(self) -> str:
        return self.resolved_s3_access_key

    @property
    def resolved_spaces_secret(self) -> str:
        return self.resolved_s3_secret_key

    @property
    def resolved_spaces_bucket(self) -> str:
        return self.resolved_s3_bucket

    @property
    def resolved_spaces_region(self) -> str:
        return self.resolved_s3_region

    @property
    def resolved_spaces_endpoint(self) -> str:
        return self.resolved_s3_endpoint

    @property
    def resolved_spaces_cdn_base_url(self) -> str:
        return self.resolved_s3_cdn_base_url

    @field_validator(
        "auth_secret",
        "do_spaces_key",
        "do_spaces_secret",
        "do_spaces_bucket",
        "do_spaces_endpoint",
        "do_spaces_cdn_base_url",
        "spaces_key",
        "spaces_secret",
        "huggingface_token",
        mode="before",
    )
    @classmethod
    def strip_env_quotes(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().strip('"').strip("'")
        return value

    @field_validator("storage_backend", "storage_provider", "gpu_provider", "gpu_mode")
    @classmethod
    def normalize_lowercase(cls, value: str) -> str:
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
