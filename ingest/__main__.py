"""Command line entry point: `uv run python -m ingest`."""

import argparse
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from ingest.run import ingest_all, is_healthy, load_companies, write_ndjson


def main() -> int:
    parser = argparse.ArgumentParser(prog="ingest", description="Fetch today's job postings.")
    parser.add_argument("--source", help="only run this source")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    companies = load_companies()
    if args.source:
        if args.source not in companies:
            parser.error(f"unknown source, choose from: {', '.join(companies)}")
        companies = {args.source: companies[args.source]}

    day = datetime.now(UTC).date()
    results = ingest_all(companies, day, args.data_dir)
    for r in results:
        print(
            f"{r.source}: {r.boards - len(r.failed_boards)}/{r.boards} boards, "
            f"{r.fetched} jobs, {len(r.postings)} relevant"
        )

    # A single-source run gets its own file name, so the loader never mistakes it for a full day.
    suffix = f"-{args.source}" if args.source else ""
    output = args.data_dir / "postings" / f"{day.isoformat()}{suffix}.ndjson.gz"
    write_ndjson((p for r in results for p in r.postings), output)
    print(f"wrote {output}")

    broken = [r.source for r in results if not is_healthy(r)]
    if broken:
        print(f"unhealthy sources: {', '.join(broken)}", file=sys.stderr)
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
