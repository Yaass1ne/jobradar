"""Collect the posts to label for training. Three steps, run from the repo root:

1. `python -m extractor.training_posts load` puts other tech jobs from the local raw cache into a
   separate dataset, so they never mix with the postings used for matching.
2. `BQ_RAW_DATASET=raw_training BQ_DBT_DATASET=jobradar_training dbt build --profiles-dir .`
   (in warehouse/dbt) cleans them with exactly the same models.
3. `python -m extractor.training_posts export` writes data/train/posts.jsonl, without gold jobs.
"""

import argparse
import gzip
import json
import os
import re
from dataclasses import asdict
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from google.cloud import bigquery

from evals.split import POSTS_FILE as GOLD_FILE
from evals.split import exclude_gold, job_identity
from extractor.prompt import Post
from ingest.load import ensure_table, load_day
from ingest.run import write_ndjson
from ingest.scope import is_relevant_title
from ingest.sources import SOURCES

DATASET = "raw_training"
TRAIN_FILE = Path("data/train/posts.jsonl")
_TECH = re.compile(
    r"\b(engineer|developer|d[ée]veloppeur|ing[ée]nieur|architect|scientist|analyst|devops|sre)\b",
    re.IGNORECASE,
)

QUERY = """
    select posting_key, title, company, location_text as location, workplace_type,
           salary_text, description
    from (
        select *, 1 as priority from jobradar.job_postings
        union all
        select *, 2 as priority from jobradar_training.job_postings
    )
    order by priority, farm_fingerprint(posting_key)
"""


def is_extra_title(title: str) -> bool:
    """Tech jobs that the daily ingestion leaves out."""
    return _TECH.search(title) is not None and not is_relevant_title(title)


def load_extra(client: bigquery.Client, raw_dir: Path, location: str) -> int:
    day = date.fromisoformat(raw_dir.name)
    postings = []
    for path in sorted(raw_dir.glob("*/*.json.gz")):
        body = json.loads(gzip.decompress(path.read_bytes()))
        board = path.name.removesuffix(".json.gz")
        parsed = SOURCES[path.parent.name].parse(body, board, day)
        postings += [posting for posting in parsed if is_extra_title(posting.title)]
    file = Path("data/train") / f"extra-{day}.ndjson.gz"
    write_ndjson(postings, file)
    return load_day(client, ensure_table(client, DATASET, location), file, day)


def export(client: bigquery.Client, limit: int) -> int:
    rows = [Post(**dict(row)) for row in client.query(QUERY).result()]
    with GOLD_FILE.open(encoding="utf-8") as file:
        gold = [Post(**json.loads(line)) for line in file]
    seen, chosen = set(), []
    for post in exclude_gold(rows, gold):
        identity = job_identity(post.company, post.title)
        if identity not in seen and post.description not in seen:
            seen |= {identity, post.description}
            chosen.append(post)
    chosen = chosen[:limit]
    with TRAIN_FILE.open("w", encoding="utf-8", newline="\n") as file:
        file.writelines(json.dumps(asdict(post), ensure_ascii=False) + "\n" for post in chosen)
    return len(chosen)


def main() -> None:
    parser = argparse.ArgumentParser(prog="extractor.training_posts")
    parser.add_argument("step", choices=["load", "export"])
    parser.add_argument("--limit", type=int, default=2200)
    args = parser.parse_args()
    load_dotenv()
    location = os.environ.get("BQ_LOCATION", "EU")
    client = bigquery.Client(project=os.environ["GCP_PROJECT_ID"], location=location)
    if args.step == "load":
        latest = max(path for path in Path("data/raw").iterdir() if path.is_dir())
        print(f"loaded {load_extra(client, latest, location)} extra postings")
    else:
        print(f"wrote {export(client, args.limit)} posts to {TRAIN_FILE}")


if __name__ == "__main__":
    main()
