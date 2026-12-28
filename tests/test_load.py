from datetime import date
from unittest.mock import MagicMock

from google.cloud import bigquery

from ingest.load import SCHEMA, load_day
from ingest.models import RawPosting


def test_schema_matches_the_posting_fields():
    assert [column.name for column in SCHEMA] == list(RawPosting.__dataclass_fields__)


def test_load_replaces_only_that_days_partition(tmp_path):
    path = tmp_path / "day.ndjson.gz"
    path.write_bytes(b"")
    client = MagicMock()
    client.load_table_from_file.return_value.result.return_value.output_rows = 3
    table = bigquery.Table("p.raw.job_postings")

    assert load_day(client, table, path, date(2026, 12, 3)) == 3

    (_, destination), kwargs = client.load_table_from_file.call_args
    assert destination == "p.raw.job_postings$20261203"
    assert kwargs["job_config"].write_disposition == "WRITE_TRUNCATE"
