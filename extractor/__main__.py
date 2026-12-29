"""Extract requirements for posts in the warehouse: `uv run python -m extractor --limit 5`.

Results are appended to one file per model and prompt version. Posts already in it are skipped, so
a run stopped by the daily API limit can simply be started again the next day.
"""

import argparse
import json
import os
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
os.environ.setdefault("OTEL_SERVICE_NAME", "jobradar-extractor")  # shown on every trace

from google.cloud import bigquery  # noqa: E402
from langfuse import get_client, propagate_attributes  # noqa: E402
from openai import BadRequestError, RateLimitError  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from extractor.extract import DEFAULT_MODEL, extract, groq_client  # noqa: E402
from extractor.prompt import PROMPT_VERSION, Post  # noqa: E402

# Hash order: looks random, but is the same on every run.
POSTS_QUERY = """
    select posting_key, title, company, location_text as location, workplace_type,
           salary_text, description
    from jobradar.job_postings
    where is_active
    order by farm_fingerprint(posting_key)
"""


def query_posts() -> list[Post]:
    warehouse = bigquery.Client(
        project=os.environ["GCP_PROJECT_ID"], location=os.environ.get("BQ_LOCATION", "EU")
    )
    return [Post(**dict(row)) for row in warehouse.query(POSTS_QUERY).result()]


def read_posts(path: Path) -> list[Post]:
    with path.open(encoding="utf-8") as file:
        return [Post(**json.loads(line)) for line in file]


def read_done(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with path.open(encoding="utf-8") as file:
        return {json.loads(line)["posting_key"] for line in file}


def pending(posts: Iterable[Post], done: set[str], limit: int) -> list[Post]:
    return [post for post in posts if post.posting_key not in done][:limit]


def main() -> None:
    parser = argparse.ArgumentParser(prog="extractor", description="Extract job requirements.")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--posts", type=Path, help="JSONL file of posts, instead of the warehouse")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()

    file_name = f"{args.model.replace('/', '--')}_{PROMPT_VERSION}.jsonl"
    path = args.data_dir / "extractions" / file_name
    path.parent.mkdir(parents=True, exist_ok=True)

    source = read_posts(args.posts) if args.posts else query_posts()
    posts = pending(source, read_done(path), args.limit)

    client = groq_client()
    session = f"extract-{datetime.now(UTC):%Y%m%d-%H%M%S}"
    saved = 0
    try:
        with propagate_attributes(session_id=session), path.open("a", encoding="utf-8") as file:
            for post in posts:
                try:
                    result = extract(client, post, args.model)
                except ValidationError as error:
                    print(f"invalid answer for {post.posting_key}: {error.error_count()} errors")
                    continue
                except BadRequestError as error:
                    # Groq answers 400 when the model fails to produce JSON that fits the schema.
                    print(f"no valid answer for {post.posting_key}: {error.code}")
                    continue
                except RateLimitError:
                    print("API limit reached, run again later to continue")
                    break
                record = {"posting_key": post.posting_key, "requirements": result.model_dump()}
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
                file.flush()
                saved += 1
    finally:
        # Traces are sent in the background: without this, a short script exits before they leave.
        get_client().flush()
    print(f"extracted {saved}/{len(posts)} posts into {path}")


if __name__ == "__main__":
    main()
