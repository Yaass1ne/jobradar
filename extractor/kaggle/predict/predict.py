"""Kaggle GPU job: answer the gold posts with the base model and with the fine-tuned one.

Each GPU runs one of them. Prompt, output limits and settings are identical, so the only difference
is the LoRA adapter. Output: base.jsonl and finetuned.jsonl, scored later with `evals.run`.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

MODEL = "Qwen/Qwen2.5-1.5B-Instruct"
NAMES = ["base", "finetuned"]
# Without a limit, the base model often repeats technologies until it runs out of tokens (77 of 200
# posts; fine-tuned: 1). The longest list in the training labels has 53 items.
MAX_TOOLS = 60
WORK = Path("/kaggle/working")
INPUT = Path("/kaggle/input")


def find_adapter() -> Path:
    # The training job also saves checkpoints: take only the final "adapter" folder.
    [folder] = [path.parent for path in INPUT.rglob("adapter/adapter_config.json")]
    return folder


def worker(rank: int) -> None:
    name = NAMES[rank]
    sys.path.insert(0, str(WORK / "code"))
    from vllm import LLM, SamplingParams
    from vllm.lora.request import LoRARequest
    from vllm.sampling_params import StructuredOutputsParams

    from extractor.local_prompt import LOCAL_SYSTEM_PROMPT, strict_schema
    from extractor.prompt import Post
    from extractor.schema import JobRequirements

    lines = next(INPUT.rglob("sample.jsonl")).read_text(encoding="utf-8").splitlines()
    posts = [Post(**json.loads(line)) for line in lines]  # sample.jsonl holds the gold posts
    chats = [
        [
            {"role": "system", "content": LOCAL_SYSTEM_PROMPT},
            {"role": "user", "content": post.as_prompt()},
        ]
        for post in posts
    ]
    tuned = name == "finetuned"
    llm = LLM(MODEL, dtype="float16", max_model_len=9216, enable_lora=tuned, max_lora_rank=16)
    schema = strict_schema()
    schema["properties"]["tech_stack"]["maxItems"] = MAX_TOOLS
    params = SamplingParams(
        temperature=0,
        max_tokens=1200,
        structured_outputs=StructuredOutputsParams(json=schema),
    )
    adapter = LoRARequest("jobradar", 1, str(find_adapter())) if tuned else None

    started = time.time()
    outputs = llm.chat(chats, params, lora_request=adapter, use_tqdm=False)
    seconds = time.time() - started

    valid, failures = 0, []
    with (WORK / f"{name}.jsonl").open("w", encoding="utf-8") as file:
        for post, output in zip(posts, outputs, strict=True):
            answer = output.outputs[0]
            try:
                result = JobRequirements.model_validate_json(answer.text)
            except ValueError:  # scored as fully missed; kept in a file to see what went wrong
                reason = {"finish_reason": answer.finish_reason, "tokens": len(answer.token_ids)}
                failures.append({"posting_key": post.posting_key} | reason | {"text": answer.text})
                continue
            valid += 1
            record = {"posting_key": post.posting_key, "requirements": result.model_dump()}
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
    with (WORK / f"{name}-failures.jsonl").open("w", encoding="utf-8") as file:
        file.writelines(json.dumps(failure, ensure_ascii=False) + "\n" for failure in failures)
    print(f"{name}: {valid}/{len(posts)} valid answers in {seconds:.0f}s", flush=True)


def main() -> None:
    # The fingerprint proves which training run these answers come from.
    weights = find_adapter() / "adapter_model.safetensors"
    print("adapter sha256:", hashlib.sha256(weights.read_bytes()).hexdigest(), flush=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "vllm"], check=True)
    # Kaggle datasets are flat: rebuild the "extractor" package from the uploaded files.
    package = WORK / "code" / "extractor"
    package.mkdir(parents=True, exist_ok=True)
    source = next(INPUT.rglob("local_prompt.py")).parent
    for path in source.glob("*.py"):
        shutil.copy(path, package)
    workers = [
        subprocess.Popen(
            [sys.executable, __file__, str(rank)],
            env=os.environ | {"CUDA_VISIBLE_DEVICES": str(rank)},
        )
        for rank in range(len(NAMES))
    ]
    codes = [process.wait() for process in workers]
    shutil.rmtree(WORK / "code")
    print(f"exit codes {codes}")
    if any(codes):
        sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1].isdigit():
        worker(int(sys.argv[1]))
    else:
        main()
