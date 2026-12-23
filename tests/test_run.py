import gzip
import json
from datetime import date
from pathlib import Path

import httpx

from ingest.http import PoliteClient
from ingest.run import SourceResult, ingest_source, is_healthy, load_companies, write_ndjson
from ingest.sources import ASHBY, SOURCES

FIXTURE = json.loads((Path(__file__).parent / "fixtures/ashby.json").read_text(encoding="utf-8"))
DAY = date(2026, 12, 23)


def test_one_broken_board_does_not_stop_the_others(tmp_path):
    def handler(request):
        return (
            httpx.Response(404) if "gone" in request.url.path else httpx.Response(200, json=FIXTURE)
        )

    client = PoliteClient(transport=httpx.MockTransport(handler), sleep=lambda _: None)
    result = ingest_source(ASHBY, ["gone", "acme"], DAY, tmp_path, client)

    assert result.failed_boards == ["gone"]
    assert [p.company for p in result.postings] == ["acme"]


def test_ndjson_has_one_valid_row_per_posting(tmp_path):
    path = tmp_path / "postings" / "day.ndjson.gz"
    write_ndjson(ASHBY.parse(FIXTURE, "acme", DAY), path)

    [line] = gzip.decompress(path.read_bytes()).decode("utf-8").splitlines()
    row = json.loads(line)
    assert row["ingest_date"] == "2026-12-23"
    assert row["payload"]["location"] == "Paris"


def test_health_check():
    assert is_healthy(SourceResult("ashby", boards=4, fetched=10, failed_boards=["a"]))
    assert not is_healthy(SourceResult("ashby", boards=4, fetched=10, failed_boards=["a", "b"]))
    assert not is_healthy(SourceResult("ashby", boards=4))


def test_company_list_is_valid():
    companies = load_companies()
    assert companies.keys() == SOURCES.keys()
    for boards in companies.values():
        assert boards == sorted(set(boards))
