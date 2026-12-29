"""Kaggle GPU job: label posts with an open model. Output: one JSONL file per GPU.

Each GPU runs its own copy of the model. RUNS says what each one does:
(posts file, let the model reason first?, which share of the posts).
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

MODEL = "Qwen/Qwen3-14B-AWQ"  # Apache 2.0; the 4-bit version fits one 16 GB T4
RUNS = [("train.jsonl", True, (0, 2)), ("train.jsonl", True, (1, 2))]
TIME_LIMIT = 8 * 3600  # Kaggle stops a GPU session after 9 hours: finish cleanly before that
CHUNK = 32
WORK = Path("/kaggle/working")


def worker(rank: int) -> None:
    posts_file, reasoning, (part, parts) = RUNS[rank]
    sys.path.insert(0, str(WORK / "code"))
    from vllm import LLM, SamplingParams
    from vllm.sampling_params import StructuredOutputsParams

    from extractor.local_prompt import LOCAL_SYSTEM_PROMPT, strict_schema
    from extractor.prompt import Post
    from extractor.schema import JobRequirements

    data = next(Path("/kaggle/input").rglob(posts_file))
    lines = data.read_text(encoding="utf-8").splitlines()
    posts = [Post(**json.loads(line)) for line in lines][part::parts]
    # The weights take most of the 16 GB. Fewer parallel posts and no precompiled graphs leave
    # more room for the cache that each running post needs.
    llm = LLM(
        MODEL,
        dtype="float16",
        max_model_len=9216,
        gpu_memory_utilization=0.95,
        max_num_seqs=16,
        enforce_eager=True,
    )
    tokenizer = llm.get_tokenizer()
    think = SamplingParams(temperature=0, max_tokens=1500, stop=["</think>"])
    answer = SamplingParams(
        temperature=0,
        max_tokens=1200,
        structured_outputs=StructuredOutputsParams(json=strict_schema()),
    )

    def as_text(post: Post) -> str:
        messages = [
            {"role": "system", "content": LOCAL_SYSTEM_PROMPT},
            {"role": "user", "content": post.as_prompt()},
        ]
        return tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=reasoning
        )

    started = time.time()
    name = f"{Path(posts_file).stem}-{'reasoning' if reasoning else 'direct'}-{part}.jsonl"
    with (WORK / name).open("w", encoding="utf-8") as file:
        for start in range(0, len(posts), CHUNK):
            if time.time() - started > TIME_LIMIT:
                print(f"{name}: time limit reached", flush=True)
                break
            batch = posts[start : start + CHUNK]
            prompts = [as_text(post) for post in batch]
            if reasoning:
                # First let it reason freely, then ask for the JSON after that reasoning.
                thoughts = llm.generate(prompts, think, use_tqdm=False)
                prompts = [
                    f"{prompt}{thought.outputs[0].text}</think>\n\n"
                    for prompt, thought in zip(prompts, thoughts, strict=True)
                ]
            outputs = llm.generate(prompts, answer, use_tqdm=False)
            for post, output in zip(batch, outputs, strict=True):
                try:
                    result = JobRequirements.model_validate_json(output.outputs[0].text)
                except ValueError:
                    print(f"invalid answer for {post.posting_key}", flush=True)
                    continue
                record = {"posting_key": post.posting_key, "requirements": result.model_dump()}
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
            file.flush()
            seconds = time.time() - started
            print(f"{name}: {start + len(batch)}/{len(posts)} in {seconds:.0f}s", flush=True)


def main() -> None:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "vllm"], check=True)
    # Kaggle datasets are flat: rebuild the "extractor" package from the uploaded files.
    package = WORK / "code" / "extractor"
    package.mkdir(parents=True, exist_ok=True)
    source = next(Path("/kaggle/input").rglob("local_prompt.py")).parent
    for path in source.glob("*.py"):
        shutil.copy(path, package)
    workers = [
        subprocess.Popen(
            [sys.executable, __file__, str(rank)],
            env=os.environ | {"CUDA_VISIBLE_DEVICES": str(rank)},
        )
        for rank in range(len(RUNS))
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
