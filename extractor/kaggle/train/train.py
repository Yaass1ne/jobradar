"""Kaggle GPU job: fine-tune Qwen2.5-1.5B with LoRA, on two T4s. Output: the adapter folder.

LoRA in short: the 1.5 billion original weights stay frozen. Beside some layers we add two small
matrices, and only those are trained (about 1% of the size). It fits on a free GPU, and the result
is a small file that is applied on top of the public base model.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

MODEL = "Qwen/Qwen2.5-1.5B-Instruct"
EPOCHS = 2
MAX_TOKENS = 7168  # longer than the longest post with its prompt, so nothing is cut
WORK = Path("/kaggle/working")


def train() -> None:
    # One process per GPU: separate cache folders, so they never create the same file at once.
    os.environ["XDG_DATA_HOME"] = f"/tmp/data-{os.environ.get('LOCAL_RANK', '0')}"

    from datasets import load_dataset
    from peft import LoraConfig
    from trl import SFTConfig, SFTTrainer

    data = next(Path("/kaggle/input").rglob("validation.jsonl")).parent
    files = {name: str(data / f"{name}.jsonl") for name in ("train", "validation")}
    dataset = load_dataset("json", data_files=files)

    config = SFTConfig(
        output_dir=str(WORK / "checkpoints"),
        num_train_epochs=EPOCHS,
        per_device_train_batch_size=1,
        per_device_eval_batch_size=1,
        gradient_accumulation_steps=8,  # 2 GPUs x 1 post x 8 steps = 16 posts per update
        gradient_checkpointing=True,  # recompute instead of store: slower, but fits in 16 GB
        learning_rate=2e-4,
        lr_scheduler_type="cosine",
        warmup_steps=10,
        max_length=MAX_TOKENS,
        fp16=True,  # the T4 has no bfloat16
        bf16=False,
        model_init_kwargs={"dtype": "float16"},
        logging_steps=5,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        ddp_find_unused_parameters=False,
        report_to="none",
        seed=0,
    )
    lora = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        target_modules="all-linear",
        task_type="CAUSAL_LM",
    )
    trainer = SFTTrainer(
        model=MODEL,
        args=config,
        train_dataset=dataset["train"],
        eval_dataset=dataset["validation"],
        peft_config=lora,
    )
    before = trainer.evaluate()
    trainer.train()
    after = trainer.evaluate()
    trainer.save_model(str(WORK / "adapter"))
    if trainer.is_world_process_zero():
        report = {"before": before, "after": after, "log": trainer.state.log_history}
        (WORK / "training.json").write_text(json.dumps(report, indent=2))
        print(f"validation loss: {before['eval_loss']:.4f} -> {after['eval_loss']:.4f}", flush=True)


def main() -> None:
    packages = ["trl", "peft", "transformers", "accelerate", "datasets"]
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", *packages], check=True)
    launch = ["accelerate", "launch", "--multi_gpu", "--num_processes", "2"]
    launch += ["--mixed_precision", "fp16", __file__, "train"]
    env = os.environ | {"TOKENIZERS_PARALLELISM": "false", "USE_HUB_KERNELS": "NO"}
    sys.exit(subprocess.run(launch, env=env).returncode)


if __name__ == "__main__":
    train() if "train" in sys.argv[1:] else main()
