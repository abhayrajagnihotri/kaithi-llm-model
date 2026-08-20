"""LoRA / QLoRA fine-tuning trainer using HuggingFace Transformers + PEFT."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from backend.config.training import FineTuneConfig
from backend.utils.huggingface_auth import hf_pretrained_kwargs

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[int, int, str], None]


@dataclass(frozen=True)
class LoRATrainingResult:
    success: bool
    output_path: str
    logs: str
    total_steps: int
    error: str | None = None


class LoRATrainer:
    """Parameter-efficient fine-tuning with LoRA or QLoRA."""

    def train(
        self,
        *,
        train_path: str,
        validation_path: str,
        output_path: str,
        config: FineTuneConfig,
        model_name: str,
        simulation_mode: bool = False,
        on_progress: ProgressCallback | None = None,
    ) -> LoRATrainingResult:
        if simulation_mode:
            return self._simulate(
                train_path=train_path,
                output_path=output_path,
                config=config,
                model_name=model_name,
                on_progress=on_progress,
            )
        return self._train_real(
            train_path=train_path,
            validation_path=validation_path,
            output_path=output_path,
            config=config,
            model_name=model_name,
            on_progress=on_progress,
        )

    def _simulate(
        self,
        *,
        train_path: str,
        output_path: str,
        config: FineTuneConfig,
        model_name: str,
        on_progress: ProgressCallback | None,
    ) -> LoRATrainingResult:
        train_file = Path(train_path)
        if not train_file.is_file():
            return LoRATrainingResult(
                success=False,
                output_path=output_path,
                logs="",
                total_steps=0,
                error=f"Missing train file: {train_path}",
            )

        line_count = sum(1 for line in train_file.open(encoding="utf-8") if line.strip())
        total_steps = max(1, line_count * config.epochs // max(config.batch_size, 1))
        out_dir = Path(output_path)
        out_dir.mkdir(parents=True, exist_ok=True)

        for step in range(1, total_steps + 1):
            if on_progress:
                on_progress(step, total_steps, f"Simulated training step {step}/{total_steps}")
            time.sleep(0.01)

        adapter_dir = out_dir / "adapter"
        adapter_dir.mkdir(parents=True, exist_ok=True)
        (adapter_dir / "adapter_config.json").write_text(
            json.dumps(
                {
                    "model_name": model_name,
                    "base_model": config.base_model,
                    "mode": "simulation",
                    "lora_rank": config.lora_rank,
                    "epochs": config.epochs,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        (adapter_dir / "training_config.json").write_text(
            config.to_json(), encoding="utf-8"
        )
        (out_dir / "tokenizer_config.json").write_text(
            json.dumps({"simulated": True, "model": model_name}),
            encoding="utf-8",
        )

        logs = (
            f"Simulated LoRA training for {model_name} "
            f"({total_steps} steps, rank={config.lora_rank})"
        )
        logger.info(logs)
        return LoRATrainingResult(
            success=True,
            output_path=str(out_dir),
            logs=logs,
            total_steps=total_steps,
        )

    def _train_real(
        self,
        *,
        train_path: str,
        validation_path: str,
        output_path: str,
        config: FineTuneConfig,
        model_name: str,
        on_progress: ProgressCallback | None,
    ) -> LoRATrainingResult:
        try:
            import torch
            from datasets import Dataset as HFDataset
            from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
            from transformers import (
                AutoModelForCausalLM,
                AutoTokenizer,
                DataCollatorForLanguageModeling,
                Trainer,
                TrainingArguments,
            )
        except ImportError as exc:
            return LoRATrainingResult(
                success=False,
                output_path=output_path,
                logs="",
                total_steps=0,
                error=f"Training dependencies missing: {exc}",
            )

        if not torch.cuda.is_available():
            return LoRATrainingResult(
                success=False,
                output_path=output_path,
                logs="",
                total_steps=0,
                error="CUDA not available for real LoRA training.",
            )

        out_dir = Path(output_path)
        out_dir.mkdir(parents=True, exist_ok=True)

        try:
            auth = hf_pretrained_kwargs()
            tokenizer = AutoTokenizer.from_pretrained(
                config.base_model,
                trust_remote_code=True,
                **auth,
            )
            if tokenizer.pad_token is None:
                tokenizer.pad_token = tokenizer.eos_token

            load_kwargs: dict = {"trust_remote_code": True}
            if config.use_qlora:
                try:
                    from transformers import BitsAndBytesConfig

                    load_kwargs["quantization_config"] = BitsAndBytesConfig(
                        load_in_4bit=True,
                        bnb_4bit_compute_dtype=torch.float16,
                        bnb_4bit_use_double_quant=True,
                        bnb_4bit_quant_type="nf4",
                    )
                    load_kwargs["device_map"] = "auto"
                except ImportError:
                    logger.warning("bitsandbytes unavailable — falling back to fp16 LoRA.")
                    load_kwargs["torch_dtype"] = torch.float16
                    load_kwargs["device_map"] = "auto"
            else:
                load_kwargs["torch_dtype"] = torch.float16
                load_kwargs["device_map"] = "auto"

            model = AutoModelForCausalLM.from_pretrained(
                config.base_model,
                **load_kwargs,
                **auth,
            )
            if config.use_qlora:
                model = prepare_model_for_kbit_training(model)

            lora_config = LoraConfig(
                r=config.lora_rank,
                lora_alpha=config.lora_alpha,
                lora_dropout=config.lora_dropout,
                bias="none",
                task_type="CAUSAL_LM",
                target_modules=["q_proj", "v_proj", "k_proj", "o_proj"],
            )
            model = get_peft_model(model, lora_config)

            train_texts = self._load_formatted_records(train_path)
            val_texts = self._load_formatted_records(validation_path) or train_texts[:2]

            def tokenize(batch):
                return tokenizer(
                    batch["text"],
                    truncation=True,
                    max_length=config.max_seq_length,
                    padding="max_length",
                )

            train_ds = HFDataset.from_dict({"text": train_texts}).map(tokenize, batched=True)
            val_ds = HFDataset.from_dict({"text": val_texts}).map(tokenize, batched=True)

            total_steps = max(
                1,
                (len(train_texts) // max(config.batch_size, 1)) * config.epochs,
            )

            class _ProgressTrainer(Trainer):
                def log(self, logs, *args, **kwargs):
                    super().log(logs, *args, **kwargs)
                    step = logs.get("global_step") or logs.get("step") or 0
                    if on_progress and step:
                        on_progress(int(step), total_steps, f"Training step {step}/{total_steps}")

            args = TrainingArguments(
                output_dir=str(out_dir),
                num_train_epochs=config.epochs,
                per_device_train_batch_size=config.batch_size,
                per_device_eval_batch_size=config.batch_size,
                learning_rate=config.learning_rate,
                gradient_accumulation_steps=config.gradient_accumulation_steps,
                warmup_ratio=config.warmup_ratio,
                weight_decay=config.weight_decay,
                logging_steps=10,
                save_steps=max(50, total_steps // 2),
                eval_strategy="epoch",
                report_to=[],
                fp16=True,
            )

            trainer = _ProgressTrainer(
                model=model,
                args=args,
                train_dataset=train_ds,
                eval_dataset=val_ds,
                data_collator=DataCollatorForLanguageModeling(tokenizer=tokenizer, mlm=False),
            )
            trainer.train()

            adapter_dir = out_dir / "adapter"
            adapter_dir.mkdir(parents=True, exist_ok=True)
            model.save_pretrained(str(adapter_dir))
            tokenizer.save_pretrained(str(out_dir))
            (out_dir / "training_config.json").write_text(config.to_json(), encoding="utf-8")

            logs = f"LoRA training completed for {model_name} ({total_steps} steps)"
            return LoRATrainingResult(
                success=True,
                output_path=str(out_dir),
                logs=logs,
                total_steps=total_steps,
            )
        except Exception as exc:
            logger.exception("LoRA training failed")
            return LoRATrainingResult(
                success=False,
                output_path=output_path,
                logs="",
                total_steps=0,
                error=str(exc),
            )

    @staticmethod
    def _load_formatted_records(path: str) -> list[str]:
        texts: list[str] = []
        file_path = Path(path)
        if not file_path.is_file():
            return texts
        for line in file_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            try:
                record = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if not isinstance(record, dict):
                continue
            instruction = record.get("instruction", "Translate Kaithi to Hindi")
            inp = record.get("input", "")
            out = record.get("output", "")
            texts.append(f"### Instruction:\n{instruction}\n### Input:\n{inp}\n### Output:\n{out}")
        return texts
