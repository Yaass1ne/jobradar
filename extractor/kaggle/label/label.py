"""Kaggle GPU job: label posts with an open model, using the same prompt and schema as Groq.

It runs one copy of the model per GPU, each on half of the posts. Output: labels.jsonl.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

MODEL = "Qwen/Qwen3-14B-AWQ"  # Apache 2.0; the 4-bit version fits one 16 GB T4
POSTS = "sample.jsonl"  # sample.jsonl for a trial, train.jsonl for the full run
CHUNK = 64
WORK = Path("/kaggle/working")


def find_input() -> Path:
    return next(Path("/kaggle/input").rglob("sample.jsonl")).parent


def worker(rank: int, world: int) -> None:
    data = find_input()
    sys.path.insert(0, str(data))
    from prompt import SYSTEM_PROMPT, Post
    from schema import JobRequirements
    from vllm import LLM, SamplingParams
    from vllm.sampling_params import StructuredOutputsParams

    lines = (data / POSTS).read_text(encoding="utf-8").splitlines()
    posts = [Post(**json.loads(line)) for line in lines][rank::world]
    llm = LLM(MODEL, dtype="float16", max_model_len=8192, gpu_memory_utilization=0.92)
    params = SamplingParams(
        temperature=0,
        max_tokens=1200,
        structured_outputs=StructuredOutputsParams(json=JobRequirements.model_json_schema()),
    )
    started = time.time()
    with (WORK / f"part-{rank}.jsonl").open("w", encoding="utf-8") as file:
        for start in range(0, len(posts), CHUNK):
            batch = posts[start : start + CHUNK]
            chats = [
                [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": post.as_prompt()},
                ]
                for post in batch
            ]
            outputs = llm.chat(chats, params, chat_template_kwargs={"enable_thinking": False})
            for post, output in zip(batch, outputs, strict=True):
                try:
                    result = JobRequirements.model_validate_json(output.outputs[0].text)
                except ValueError:
                    print(f"invalid answer for {post.posting_key}")
                    continue
                record = {"posting_key": post.posting_key, "requirements": result.model_dump()}
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
            file.flush()
            print(f"gpu {rank}: {start + len(batch)}/{len(posts)} in {time.time() - started:.0f}s")


def main() -> None:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "vllm"], check=True)
    gpus = subprocess.check_output(["nvidia-smi", "-L"], text=True).strip().splitlines()
    print("\n".join(gpus), flush=True)
    workers = [
        subprocess.Popen(
            [sys.executable, __file__, str(rank), str(len(gpus))],
            env=os.environ | {"CUDA_VISIBLE_DEVICES": str(rank)},
        )
        for rank in range(len(gpus))
    ]
    codes = [process.wait() for process in workers]
    parts = [path.read_text(encoding="utf-8") for path in sorted(WORK.glob("part-*.jsonl"))]
    (WORK / "labels.jsonl").write_text("".join(parts), encoding="utf-8")
    print(f"labelled {sum(part.count(chr(10)) for part in parts)} posts, exit codes {codes}")
    if any(codes):
        sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1].isdigit():
        worker(int(sys.argv[1]), int(sys.argv[2]))
    else:
        main()
