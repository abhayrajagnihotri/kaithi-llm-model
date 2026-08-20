"""FastAPI training worker — runs on GPU instances."""

from __future__ import annotations

import json
import logging
import os
import threading
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

app = FastAPI(title="Kaithi Training Worker", version="1.0.0")

_active_jobs: dict[str, dict[str, Any]] = {}
_lock = threading.Lock()


class TrainingStartRequest(BaseModel):
    job_id: str = Field(..., min_length=1)
    model: str
    dataset: dict[str, Any] = Field(default_factory=dict)
    training_config: dict[str, Any] = Field(default_factory=dict)
    worker_env: dict[str, str] = Field(default_factory=dict)


def _apply_worker_env(worker_env: dict[str, str]) -> None:
    for key, value in worker_env.items():
        if value:
            os.environ[key] = value


@app.get("/health")
def health() -> dict[str, Any]:
    required = ("SPACE_BUCKET", "DATASET_PATH", "MODEL_OUTPUT_PATH")
    missing = [key for key in required if not os.environ.get(key)]
    status = "ok" if not missing else "degraded"
    return {
        "status": status,
        "service": "kaithi-training-worker",
        "missing_env": missing,
    }


class TrainingStopRequest(BaseModel):
    job_id: str


@app.post("/training/start")
def start_training(payload: TrainingStartRequest) -> dict[str, Any]:
    if payload.worker_env:
        _apply_worker_env(payload.worker_env)
    if payload.training_config:
        os.environ["TRAINING_CONFIG"] = json.dumps(payload.training_config)
    if payload.model:
        os.environ["MODEL_NAME"] = payload.model
    with _lock:
        if payload.job_id in _active_jobs and _active_jobs[payload.job_id].get("running"):
            raise HTTPException(status_code=409, detail="Job already running.")

        _active_jobs[payload.job_id] = {
            "running": True,
            "status": "DATASET_PREPARATION",
            "progress": 0.0,
            "epoch": 0,
            "total_epochs": payload.training_config.get("epochs", 3),
            "loss": None,
            "current_step": 0,
            "total_steps": None,
            "logs": "",
            "error_message": None,
        }

    thread = threading.Thread(
        target=_run_training,
        args=(payload.job_id, payload.model, payload.dataset, payload.training_config),
        daemon=True,
    )
    thread.start()
    return {"success": True, "job_id": payload.job_id, "status": "DATASET_PREPARATION"}


@app.get("/training/status/{job_id}")
def get_status(job_id: str) -> dict[str, Any]:
    with _lock:
        job = _active_jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        return {
            "job_id": job_id,
            "status": job["status"],
            "progress": job["progress"],
            "epoch": job["epoch"],
            "total_epochs": job["total_epochs"],
            "loss": job["loss"],
            "current_step": job["current_step"],
            "total_steps": job["total_steps"],
            "error_message": job.get("error_message"),
        }


@app.get("/training/logs/{job_id}")
def get_logs(job_id: str) -> dict[str, Any]:
    with _lock:
        job = _active_jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        return {"job_id": job_id, "logs": job.get("logs", "")}


@app.post("/training/stop")
def stop_training(payload: TrainingStopRequest) -> dict[str, Any]:
    with _lock:
        job = _active_jobs.get(payload.job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        job["running"] = False
        job["status"] = "FAILED"
        job["error_message"] = "Stopped by admin."
    return {"success": True, "job_id": payload.job_id}


def _update_job(job_id: str, **fields: Any) -> None:
    with _lock:
        job = _active_jobs.get(job_id)
        if job:
            job.update(fields)


def _append_log(job_id: str, message: str) -> None:
    with _lock:
        job = _active_jobs.get(job_id)
        if job:
            job["logs"] = f"{job.get('logs', '')}\n{message}".strip()


def _run_training(
    job_id: str,
    model: str,
    dataset: dict[str, Any],
    training_config: dict[str, Any],
) -> None:
    from backend.models.database import SessionLocal
    from backend.models.training_job import TrainingJob
    from backend.services.gpu_training_pipeline import GpuTrainingPipelineService

    db = SessionLocal()
    try:
        job = db.get(TrainingJob, job_id)
        if job is None:
            _update_job(job_id, status="FAILED", error_message="Job not found in database.")
            return

        if training_config:
            job.training_config_json = json.dumps(training_config)
        if model:
            job.model_name = model
        db.commit()

        def sync_progress() -> None:
            db.refresh(job)
            _update_job(
                job_id,
                status=job.status.value,
                progress=job.progress,
                epoch=job.current_epoch,
                total_epochs=job.total_epochs or training_config.get("epochs", 3),
                loss=job.current_loss,
                current_step=job.current_step,
                total_steps=job.total_steps,
                logs=job.training_logs or "",
            )

        _update_job(job_id, status="DATASET_PREPARATION", progress=5.0)
        result = GpuTrainingPipelineService().run(db, job_id)

        sync_progress()
        if result.get("success"):
            _update_job(job_id, status="COMPLETED", progress=100.0, running=False)
        else:
            _update_job(
                job_id,
                status="FAILED",
                error_message=result.get("error", "Training failed"),
                running=False,
            )
    except Exception as exc:
        logger.exception("Training worker failed for job %s", job_id)
        _update_job(job_id, status="FAILED", error_message=str(exc), running=False)
        _append_log(job_id, f"ERROR: {exc}")
    finally:
        db.close()


def main() -> None:
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8080, log_level="info")


if __name__ == "__main__":
    main()
