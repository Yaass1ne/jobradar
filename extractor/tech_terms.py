"""Sort the labelled tech terms into real technologies and everything else.

The labelling model finds nearly all technologies but also lists skills and topics ("debugging",
"distributed systems"). Each distinct term is judged once here, which is far cheaper than labelling
the posts again. `python -m extractor.tech_terms --labels FILE [FILE ...]` writes {term: true/false}
and continues where it stopped.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # before the Langfuse import below, which reads its keys

from langfuse import get_client  # noqa: E402
from openai import BadRequestError  # noqa: E402

from evals.run import read_requirements  # noqa: E402
from extractor.extract import groq_client  # noqa: E402

MODEL = "openai/gpt-oss-20b"  # has its own daily quota, separate from the baseline model
BATCH = 60
TERMS_FILE = Path("data/train/tech_terms.json")

PROMPT = """\
You get a list of terms found in job posts, one per line. Copy each term into one of two lists, \
exactly as written: technologies or others.

technologies: specific things with a name: a programming language, framework, library, database, \
tool, software product, cloud platform or service, operating system, protocol, file format or \
hardware interface. Examples: Python, C, R, Kafka, S3, Excel, Salesforce, gRPC, OAuth, \
CUDA, PCIe, GitHub, GitHub Actions, Postgres.

others: skills, methods, fields and generic categories. Examples: debugging, \
distributed systems, machine learning, LLMs, RAG, APIs, CI/CD, observability, databases, \
containers, vector databases, data pipelines, security, infrastructure as code, cloud platforms.
"""
SCHEMA = {
    "type": "object",
    "properties": {
        "technologies": {"type": "array", "items": {"type": "string"}},
        "others": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["technologies", "others"],
    "additionalProperties": False,
}

# Frequent terms the model got wrong, corrected by hand after reading its answers.
CORRECTIONS = dict.fromkeys(
    ["llamaindex", "n8n", "mcp", "model context protocol", "mcp servers", "nccl", "fsdp", "perf"]
    + ["agent bricks", "pigment", "unix", "axi", "eppo", "gams", "greenhouse", "canoe", "etap"],
    True,
) | dict.fromkeys(
    ["containers", "vector databases", "databases", "cloud infrastructure", "gpu", "shell", "apm"]
    + ["evals", "erp", "devsecops", "cad", "rlhf", "sft", "sensors", "sdk", "cli", "sast", "nosql"]
    + ["rest api", "restful apis", "webhooks", "sso", "rbac", "service mesh", "transformer", "soar"]
    + ["data mesh", "detection engineering", "elt", "reverse etl", "spectrum analyzers"],
    False,
)


def judge(client, terms: list[str], model: str = MODEL) -> dict[str, bool]:
    """Judge a batch. Terms the model skipped or put in both lists are left out."""
    try:
        completion = client.chat.completions.create(
            name="judge-tech-terms",
            model=model,
            messages=[
                {"role": "system", "content": PROMPT},
                {"role": "user", "content": "\n".join(terms)},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "sorted_terms", "strict": True, "schema": SCHEMA},
            },
            temperature=0,
            reasoning_effort="low",
            max_completion_tokens=3000,
        )
    except BadRequestError:  # the answer was not valid JSON: a smaller batch usually works
        if len(terms) == 1:
            return {}
        half = len(terms) // 2
        return judge(client, terms[:half], model) | judge(client, terms[half:], model)
    answer = json.loads(completion.choices[0].message.content or "")
    yes, no = ({term.casefold() for term in answer[name]} for name in ("technologies", "others"))
    return {term: term in yes for term in terms if (term in yes) != (term in no)}


def main() -> None:
    parser = argparse.ArgumentParser(prog="extractor.tech_terms")
    parser.add_argument("--labels", nargs="+", type=Path, required=True)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--out", type=Path, default=TERMS_FILE)
    args = parser.parse_args()

    counts = Counter()
    for path in args.labels:
        for label in read_requirements(path).values():
            counts.update({tool.casefold() for tool in label["tech_stack"]})
    known = json.loads(args.out.read_text(encoding="utf-8")) if args.out.exists() else {}
    todo = [term for term, _ in counts.most_common() if term not in known]
    print(f"{len(counts)} distinct terms, {len(todo)} to judge", flush=True)

    client = groq_client()
    # Terms left without a verdict stay out of the file: run the command again to judge them.
    for start in range(0, len(todo), BATCH):
        known |= judge(client, todo[start : start + BATCH], args.model)
        args.out.write_text(json.dumps(known, ensure_ascii=False, indent=0), encoding="utf-8")
    get_client().flush()
    known |= {term: verdict for term, verdict in CORRECTIONS.items() if term in known}
    args.out.write_text(json.dumps(known, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{sum(known.values())} technologies, {len(known) - sum(known.values())} others")


if __name__ == "__main__":
    main()
