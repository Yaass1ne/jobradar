"""Score extraction files: `uv run --group extractor python -m evals.run FILE [FILE ...]`."""

import argparse
import json
from pathlib import Path

from evals.metrics import FIELDS, macro_f1, score

GOLD_LABELS = Path("data/gold/labels.jsonl")


def read_requirements(path: Path) -> dict[str, dict]:
    with path.open(encoding="utf-8") as file:
        records = [json.loads(line) for line in file if line.strip()]
    return {record["posting_key"]: record["requirements"] for record in records}


def main() -> None:
    parser = argparse.ArgumentParser(prog="evals.run")
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--gold", type=Path, default=GOLD_LABELS)
    args = parser.parse_args()
    gold = read_requirements(args.gold)

    for path in args.files:
        predicted = read_requirements(path)
        scores = score(gold, predicted)
        answered = len(gold.keys() & predicted.keys())
        print(f"\n{path.name}: {answered}/{len(gold)} gold posts answered")
        print(f"{'field':<22}{'precision':>10}{'recall':>8}{'F1':>7}{'exact':>7}{'items':>7}")
        for field in FIELDS:
            s = scores[field]
            print(
                f"{field:<22}{s.precision:>10.3f}{s.recall:>8.3f}{s.f1:>7.3f}"
                f"{s.exact_rate:>7.3f}{s.correct + s.missed:>7}"
            )
        print(f"macro F1: {macro_f1(scores):.3f}")


if __name__ == "__main__":
    main()
