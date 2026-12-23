import json
from datetime import date
from pathlib import Path

import pytest

from ingest.sources import SOURCES

FIXTURES = Path(__file__).parent / "fixtures"
DAY = date(2026, 12, 23)


@pytest.mark.parametrize(
    ("source", "posting_id", "title", "url"),
    [
        ("ashby", "a-1", "Machine Learning Engineer", "https://jobs.ashbyhq.com/acme/a-1"),
        ("greenhouse", "101", "Data Engineer", "https://job-boards.greenhouse.io/acme/jobs/101"),
        ("lever", "l-1", "Data Scientist", "https://jobs.lever.co/acme/l-1"),
    ],
)
def test_parse_maps_key_fields_and_keeps_payload(source, posting_id, title, url):
    body = json.loads((FIXTURES / f"{source}.json").read_text(encoding="utf-8"))

    # Exactly one result also proves that Ashby's unlisted job is skipped.
    [posting] = SOURCES[source].parse(body, "acme", DAY)

    assert (posting.source, posting.company, posting.ingest_date) == (source, "acme", DAY)
    assert (posting.posting_id, posting.title, posting.url) == (posting_id, title, url)
    assert str(posting.payload["id"]) == posting_id
