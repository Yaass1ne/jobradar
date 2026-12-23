"""Fetch every configured board and write today's relevant postings to one NDJSON file."""

import gzip
import json
import logging
import tomllib
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

import httpx

from ingest.http import PoliteClient, cached
from ingest.models import RawPosting
from ingest.scope import is_relevant_title
from ingest.sources import SOURCES, Source

log = logging.getLogger(__name__)
COMPANIES_FILE = Path(__file__).with_name("companies.toml")


@dataclass
class SourceResult:
    source: str
    boards: int
    fetched: int = 0
    postings: list[RawPosting] = field(default_factory=list)
    failed_boards: list[str] = field(default_factory=list)


def load_companies(path: Path = COMPANIES_FILE) -> dict[str, list[str]]:
    config = tomllib.loads(path.read_text(encoding="utf-8"))
    return {source: section["boards"] for source, section in config.items()}


def ingest_source(
    source: Source, boards: list[str], day: date, data_dir: Path, client: PoliteClient
) -> SourceResult:
    """Fetch the boards one by one. A broken board is recorded and does not stop the others."""
    result = SourceResult(source.name, boards=len(boards))
    for board in boards:
        cache_file = data_dir / "raw" / day.isoformat() / source.name / f"{board}.json.gz"
        try:
            url = source.url(board)
            body = cached(cache_file, lambda url=url: client.get_json(url))
            postings = source.parse(body, board, day)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as error:
            log.warning("%s/%s failed: %r", source.name, board, error)
            result.failed_boards.append(board)
            continue
        result.fetched += len(postings)
        result.postings += [p for p in postings if is_relevant_title(p.title)]
    return result


def ingest_all(companies: dict[str, list[str]], day: date, data_dir: Path) -> list[SourceResult]:
    """Run the sources side by side: different servers, so each still gets one request at a time."""
    with ThreadPoolExecutor(max_workers=len(companies)) as pool:
        futures = [
            pool.submit(ingest_source, SOURCES[name], boards, day, data_dir, PoliteClient())
            for name, boards in companies.items()
        ]
        return [future.result() for future in futures]


def write_ndjson(postings: Iterable[RawPosting], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8", newline="\n") as file:
        for posting in postings:
            file.write(json.dumps(asdict(posting), default=str, ensure_ascii=False) + "\n")


def is_healthy(result: SourceResult) -> bool:
    """A source is broken if it returned no jobs, or if over a quarter of its boards failed."""
    return result.fetched > 0 and len(result.failed_boards) <= result.boards / 4
