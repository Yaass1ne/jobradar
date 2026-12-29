"""Choose the ~200 gold posts once: `uv run --group extractor python -m evals.split`.

Only the posting keys are committed. The text is saved in data/ (git-ignored), because a post can
disappear from its job board and from the warehouse.
"""

import json
import os
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict
from pathlib import Path

from dotenv import load_dotenv
from google.cloud import bigquery

from extractor.prompt import Post

KEYS_FILE = Path(__file__).with_name("gold_keys.txt")
POSTS_FILE = Path("data/gold/posts.jsonl")
IN_SCOPE = 160  # what the product is for
OUT_OF_SCOPE = 40  # keeps some US-style posts, which state salary and visa more often
MAX_SIMILARITY = 0.6  # above this share of common phrases, two posts are near-copies

QUERY = """
    select posting_key, title, company, location_text as location, workplace_type,
           salary_text, description, is_in_scope
    from jobradar.job_postings
    where is_active
    order by farm_fingerprint(concat('gold', posting_key))
"""


def job_identity(company: str, title: str) -> tuple[str, str]:
    """The same job is often posted once per city: those copies count as one job."""
    return company, " ".join(title.lower().split())


def choose(rows: Iterable[dict], in_scope: int, out_of_scope: int) -> list[Post]:
    remaining = {True: in_scope, False: out_of_scope}
    seen, chosen = set(), []
    for row in rows:
        fields = dict(row)
        group = fields.pop("is_in_scope")
        identity = job_identity(fields["company"], fields["title"])
        if remaining[group] and identity not in seen:
            seen.add(identity)
            remaining[group] -= 1
            chosen.append(Post(**fields))
    return chosen


def phrases(text: str) -> set[tuple[str, ...]]:
    """Every run of five words, used to measure how much text two posts share."""
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[i : i + 5]) for i in range(max(1, len(words) - 4))}


def similarity(a: set, b: set) -> float:
    return len(a & b) / len(a | b)


def exclude_gold(posts: Iterable[Post], gold: list[Post]) -> list[Post]:
    """Posts allowed for training: no gold job, no copy in another city, and no reused text.

    Companies often reuse most of a post under another title. Learning from such a near-copy would
    make the gold score look better than it is.
    """
    held_out_jobs = {job_identity(post.company, post.title) for post in gold}
    held_out_texts = defaultdict(list)
    for post in gold:
        held_out_texts[post.company].append(phrases(post.description))

    def is_allowed(post: Post) -> bool:
        if job_identity(post.company, post.title) in held_out_jobs:
            return False
        text = phrases(post.description)
        return all(
            similarity(text, other) < MAX_SIMILARITY for other in held_out_texts[post.company]
        )

    return [post for post in posts if is_allowed(post)]


def main() -> None:
    if KEYS_FILE.exists():
        raise SystemExit(f"{KEYS_FILE} exists: the gold set is frozen, do not draw it again")
    load_dotenv()
    client = bigquery.Client(
        project=os.environ["GCP_PROJECT_ID"], location=os.environ.get("BQ_LOCATION", "EU")
    )
    gold = choose(client.query(QUERY).result(), IN_SCOPE, OUT_OF_SCOPE)
    POSTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with POSTS_FILE.open("w", encoding="utf-8", newline="\n") as file:
        file.writelines(json.dumps(asdict(post), ensure_ascii=False) + "\n" for post in gold)
    keys = "".join(f"{post.posting_key}\n" for post in gold)
    KEYS_FILE.write_text(keys, encoding="utf-8", newline="\n")
    print(f"froze {len(gold)} gold posts")


if __name__ == "__main__":
    main()
