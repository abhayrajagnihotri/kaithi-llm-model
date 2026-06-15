"""Training automation configuration."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from backend.config.settings import get_settings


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

    def min_score_fraction(self) -> float:
        """Convert 0–100 score threshold to 0.0–1.0 fraction."""
        if self.min_validation_score > 1:
            return self.min_validation_score / 100.0
        return self.min_validation_score

    def meets_quality(self, validation_score: float | None) -> bool:
        if validation_score is None:
            return False
        return validation_score >= self.min_score_fraction()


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
    )


def clear_training_config_cache() -> None:
    get_training_config.cache_clear()
