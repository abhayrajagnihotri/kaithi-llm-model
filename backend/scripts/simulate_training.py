"""Local training simulation CLI."""

from __future__ import annotations

import argparse
import os

from backend.config.settings import get_settings
from backend.config.training import clear_training_config_cache, get_training_config
from backend.models.database import SessionLocal
from backend.services.training_monitor import TrainingMonitorService
from backend.services.training_pipeline import TrainingPipelineService
from backend.workers.training_tasks import check_training_condition


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate Kaithi training automation locally.")
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Only run the training monitor check without starting a job.",
    )
    parser.add_argument(
        "--job-id",
        help="Run training pipeline for an existing job database ID.",
    )
    args = parser.parse_args()

    os.environ.setdefault("TRAINING_SIMULATION", "true")
    get_settings.cache_clear()
    clear_training_config_cache()
    config = get_training_config()
    print(f"Simulation mode={config.simulation_mode} threshold={config.threshold}")

    if args.job_id:
        db = SessionLocal()
        try:
            result = TrainingPipelineService().run(db, args.job_id)
            print(result)
        finally:
            db.close()
        return

    if args.check_only:
        result = check_training_condition()
        print(result)
        return

    db = SessionLocal()
    try:
        monitor = TrainingMonitorService()
        result = monitor.check_training_condition(db)
        print({"monitor": result})
        if result.get("job_id"):
            pipeline = TrainingPipelineService().run(db, result["job_id"])
            print({"pipeline": pipeline})
    finally:
        db.close()


if __name__ == "__main__":
    main()
