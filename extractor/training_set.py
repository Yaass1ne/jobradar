"""Turn model-made labels into fine-tuning examples.

`python -m extractor.training_set --labels FILE [FILE ...]` writes train.jsonl and validation.jsonl.
Labels that the post itself does not support are corrected first: teaching a small model to repeat
invented facts is worse than teaching it to say nothing.
"""

import argparse
import json
import random
import re
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from evals.run import read_requirements
from evals.split import KEYS_FILE, exclude_gold
from evals.split import POSTS_FILE as GOLD_FILE
from extractor.local_prompt import LOCAL_SYSTEM_PROMPT
from extractor.prompt import Post
from extractor.schema import JobRequirements

VALIDATION_SIZE = 100
_VISA = re.compile(
    r"visa|sponsor|work(ing)? permit|right to work|work authori[sz]|authori[sz]ed to work"
    r"|eligib\w+ to work|legally|permis de travail",
    re.IGNORECASE,
)
_NUMBER_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
_NUMBER_WORDS += ["ten", "eleven", "twelve"]


def is_own_product(tool: str, company: str) -> bool:
    """True for "Databricks" or "Databricks platform" in a Databricks post."""
    tool, company = (re.sub(r"\W", "", name.casefold()) for name in (tool, company))
    return len(tool) > 3 and (tool.startswith(company) or company.startswith(tool))


def clean(
    post: Post, label: dict, tech_terms: Mapping[str, bool] | None = None
) -> tuple[dict, list[str]]:
    """Return the corrected label and the names of the fields that were changed.

    tech_terms says which terms are real technologies (see tech_terms.py); unknown ones are kept.
    """
    tech_terms = tech_terms or {}
    text = " ".join(post.as_prompt().lower().split())
    fixed = dict(label)

    if not _VISA.search(text):
        fixed["visa_sponsorship"] = "not_stated"

    years = label["min_years_experience"]
    if years is not None:
        word = _NUMBER_WORDS[years] if years < len(_NUMBER_WORDS) else str(years)
        if years == 0 or not re.search(rf"\b({years}|{word})\b", text):
            fixed["min_years_experience"] = None

    salary = label["salary"]
    if salary and salary["min_amount"] is None and salary["max_amount"] is None:
        fixed["salary"] = None

    fixed["required_languages"] = list(dict.fromkeys(label["required_languages"]))
    fixed["remote_countries"] = list(dict.fromkeys(label["remote_countries"]))
    if label["work_mode"] != "remote":
        fixed["remote_countries"] = []

    stack = {tool.casefold(): tool for tool in reversed(label["tech_stack"])}
    fixed["tech_stack"] = [
        tool
        for key, tool in reversed(stack.items())
        if key in text and tech_terms.get(key, True) and not is_own_product(tool, post.company)
    ]

    return fixed, [field for field in label if fixed[field] != label[field]]


def as_example(post: Post, label: dict) -> dict:
    """TRL's prompt/completion format: only the completion is learned, not the prompt."""
    answer = JobRequirements.model_validate(label).model_dump_json()
    return {
        "prompt": [
            {"role": "system", "content": LOCAL_SYSTEM_PROMPT},
            {"role": "user", "content": post.as_prompt()},
        ],
        "completion": [{"role": "assistant", "content": answer}],
    }


def main() -> None:
    parser = argparse.ArgumentParser(prog="extractor.training_set")
    parser.add_argument("--labels", nargs="+", type=Path, required=True)
    parser.add_argument("--posts", type=Path, default=Path("data/train/posts.jsonl"))
    parser.add_argument("--tech-terms", type=Path, default=Path("data/train/tech_terms.json"))
    parser.add_argument("--out", type=Path, default=Path("data/train/sft"))
    parser.add_argument("--validation", type=int, default=VALIDATION_SIZE)
    args = parser.parse_args()

    lines = args.posts.read_text(encoding="utf-8").splitlines()
    gold = [Post(**json.loads(line)) for line in GOLD_FILE.read_text(encoding="utf-8").splitlines()]
    # Checked again here, on the final data: a near-copy of a gold post must not be learned.
    allowed = exclude_gold((Post(**json.loads(line)) for line in lines), gold)
    posts = {post.posting_key: post for post in allowed}
    labels = {}
    for path in args.labels:
        labels |= read_requirements(path)
    leaked = labels.keys() & set(KEYS_FILE.read_text(encoding="utf-8").split())
    if leaked:
        raise SystemExit(f"{len(leaked)} gold posts found in the training labels: stopping")

    used = labels.keys() & posts.keys()
    print(f"left out {len(labels) - len(used)} labelled posts that are near-copies of gold posts")
    tech_terms = json.loads(args.tech_terms.read_text(encoding="utf-8"))
    unjudged = {tool.casefold() for label in labels.values() for tool in label["tech_stack"]}
    unjudged -= tech_terms.keys()
    if unjudged:
        raise SystemExit(f"{len(unjudged)} tech terms not judged: run extractor.tech_terms first")

    changes, examples, texts = Counter(), [], set()
    for key in sorted(used):
        text = " ".join(posts[key].description.split())
        if text in texts:
            continue
        texts.add(text)
        label, changed = clean(posts[key], labels[key], tech_terms)
        changes.update(changed)
        examples.append(as_example(posts[key], label))
    random.Random(0).shuffle(examples)

    args.out.mkdir(parents=True, exist_ok=True)
    parts = {"validation": examples[: args.validation], "train": examples[args.validation :]}
    for name, part in parts.items():
        with (args.out / f"{name}.jsonl").open("w", encoding="utf-8", newline="\n") as file:
            file.writelines(json.dumps(example, ensure_ascii=False) + "\n" for example in part)
        print(f"{name}: {len(part)} examples")
    print(f"corrected labels: {dict(changes)}")


if __name__ == "__main__":
    main()
