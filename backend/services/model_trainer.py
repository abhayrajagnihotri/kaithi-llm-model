"""Model training abstraction — HuggingFace Llama with simulation fallback."""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from backend.config.training import get_training_config
from backend.utils.huggingface_auth import hf_pretrained_kwargs

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TrainingResult:
    success: bool
    output_path: str
    logs: str
    error: str | None = None


class ModelTrainer(ABC):
    @abstractmethod
    def train_model(
        self,
        *,
        dataset_path: str,
        model_name: str,
        output_path: str,
    ) -> TrainingResult:
        ...


class SimulationModelTrainer(ModelTrainer):
    """Local/dev trainer that simulates fine-tuning without GPU."""

    def train_model(
        self,
        *,
        dataset_path: str,
        model_name: str,
        output_path: str,
    ) -> TrainingResult:
        dataset_dir = Path(dataset_path)
        train_file = dataset_dir / "train.jsonl"
        if not train_file.is_file():
            return TrainingResult(
                success=False,
                output_path=output_path,
                logs="",
                error=f"Missing train.jsonl at {train_file}",
            )

        output_dir = Path(output_path)
        output_dir.mkdir(parents=True, exist_ok=True)
        checkpoint = output_dir / "simulated-checkpoint"
        checkpoint.mkdir(parents=True, exist_ok=True)
        metadata = {
            "model_name": model_name,
            "mode": "simulation",
            "train_file": str(train_file),
            "train_lines": sum(1 for _ in train_file.open(encoding="utf-8")),
        }
        (checkpoint / "trainer_state.json").write_text(
            json.dumps(metadata, indent=2),
            encoding="utf-8",
        )
        logs = f"Simulated training complete for {model_name} using {train_file}"
        logger.info(logs)
        return TrainingResult(success=True, output_path=str(checkpoint), logs=logs)


class HuggingFaceLlamaTrainer(ModelTrainer):
    """Fine-tune a Llama-family model using HuggingFace Transformers."""

    def train_model(
        self,
        *,
        dataset_path: str,
        model_name: str,
        output_path: str,
    ) -> TrainingResult:
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer, TrainingArguments
            from transformers import DataCollatorForLanguageModeling
        except ImportError as exc:
            return TrainingResult(
                success=False,
                output_path=output_path,
                logs="",
                error=f"Transformers/PyTorch not available: {exc}",
            )

        if not torch.cuda.is_available():
            return TrainingResult(
                success=False,
                output_path=output_path,
                logs="",
                error="GPU not available for HuggingFace training.",
            )

        dataset_dir = Path(dataset_path)
        train_file = dataset_dir / "train.jsonl"
        output_dir = Path(output_path)
        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            auth = hf_pretrained_kwargs()
            tokenizer = AutoTokenizer.from_pretrained(
                model_name,
                trust_remote_code=True,
                **auth,
            )
            model = AutoModelForCausalLM.from_pretrained(
                model_name,
                torch_dtype=torch.float16,
                device_map="auto",
                trust_remote_code=True,
                **auth,
            )

            texts = [
                json.loads(line)["instruction"] + "\n" + json.loads(line)["input"]
                for line in train_file.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]

            def tokenize(batch):
                return tokenizer(batch["text"], truncation=True, max_length=512)

            from datasets import Dataset as HFDataset

            hf_dataset = HFDataset.from_dict({"text": texts}).map(tokenize, batched=True)

            args = TrainingArguments(
                output_dir=str(output_dir),
                num_train_epochs=1,
                per_device_train_batch_size=1,
                logging_steps=10,
                save_steps=100,
                report_to=[],
            )
            trainer = Trainer(
                model=model,
                args=args,
                train_dataset=hf_dataset,
                data_collator=DataCollatorForLanguageModeling(tokenizer=tokenizer, mlm=False),
            )
            trainer.train()
            trainer.save_model(str(output_dir))

            logs = f"HuggingFace training completed for {model_name}"
            return TrainingResult(success=True, output_path=str(output_dir), logs=logs)
        except Exception as exc:
            logger.exception("HuggingFace training failed")
            return TrainingResult(
                success=False,
                output_path=output_path,
                logs="",
                error=str(exc),
            )


def gpu_available() -> bool:
    try:
        import torch

        return torch.cuda.is_available()
    except ImportError:
        return False


def get_model_trainer() -> ModelTrainer:
    config = get_training_config()
    if config.simulation_mode or not gpu_available():
        logger.info("Using simulation model trainer.")
        return SimulationModelTrainer()
    return HuggingFaceLlamaTrainer()
