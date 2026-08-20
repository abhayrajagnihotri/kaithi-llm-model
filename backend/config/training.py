"""Fine-tuning configuration — defaults from env, overridable per job."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from typing import Any

from backend.config.settings import get_settings


@dataclass(frozen=True)
class FineTuneConfig:
    """Configurable LoRA/QLoRA fine-tuning parameters."""

    base_model: str = "TinyLlama/TinyLlama-1.1B-Chat-v1.0"
    epochs: int = 3
    batch_size: int = 4
    learning_rate: float = 2e-4
    max_seq_length: int = 512
    lora_rank: int = 8
    lora_alpha: int = 16
    lora_dropout: float = 0.05
    use_qlora: bool = True
    gradient_accumulation_steps: int = 4
    warmup_ratio: float = 0.03
    weight_decay: float = 0.01
    checkpoint_frequency: int = 100

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> FineTuneConfig:
        if not data:
            return get_default_fine_tune_config()
        defaults = get_default_fine_tune_config().to_dict()
        merged = {**defaults, **{k: v for k, v in data.items() if v is not None}}
        return cls(**{k: merged[k] for k in defaults if k in merged})


@dataclass(frozen=True)
class TrainingConfig:
    threshold: int
    min_validation_score: float
    enabled: bool
    model_name: str
    simulation_mode: bool
    training_output_root: str
    validation_split: float
    beat_interval_seconds: int
    base_model: str
    fine_tune_defaults: FineTuneConfig = field(default_factory=FineTuneConfig)
    gpu_worker_poll_seconds: int = 30

    def min_score_fraction(self) -> float:
        if self.min_validation_score > 1:
            return self.min_validation_score / 100.0
        return self.min_validation_score

    def meets_quality(self, validation_score: float | None) -> bool:
        if validation_score is None:
            return False
        return validation_score >= self.min_score_fraction()


@lru_cache
def get_default_fine_tune_config() -> FineTuneConfig:
    settings = get_settings()
    return FineTuneConfig(
        base_model=settings.base_model_name,
        epochs=settings.training_epochs,
        batch_size=settings.training_batch_size,
        learning_rate=settings.training_learning_rate,
        max_seq_length=settings.training_max_seq_length,
        lora_rank=settings.lora_rank,
        lora_alpha=settings.lora_alpha,
        lora_dropout=settings.lora_dropout,
        use_qlora=settings.use_qlora,
        gradient_accumulation_steps=settings.training_gradient_accumulation_steps,
        checkpoint_frequency=settings.training_checkpoint_frequency,
    )


@lru_cache
def get_training_config() -> TrainingConfig:
    settings = get_settings()
    return TrainingConfig(
        threshold=settings.training_threshold,
        min_validation_score=settings.min_validation_score,
        enabled=settings.training_enabled,
        model_name=settings.model_name,
        simulation_mode=settings.training_simulation,
        training_output_root=settings.training_output_root,
        validation_split=settings.training_validation_split,
        beat_interval_seconds=settings.training_beat_interval_seconds,
        base_model=settings.base_model_name,
        fine_tune_defaults=get_default_fine_tune_config(),
        gpu_worker_poll_seconds=settings.gpu_worker_poll_seconds,
    )


def clear_training_config_cache() -> None:
    get_training_config.cache_clear()
    get_default_fine_tune_config.cache_clear()
