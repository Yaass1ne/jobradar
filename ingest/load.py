"""Load one day's NDJSON file into BigQuery: `uv run python -m ingest.load`.

Uses a batch load job (free, allowed in the BigQuery sandbox) that replaces only that day's
partition, so running it twice for the same day never creates duplicates.
"""

import argparse
import os
from datetime import UTC, date, datetime
from pathlib import Path

from google.cloud import bigquery

TABLE = "job_postings"
SCHEMA = [
    bigquery.SchemaField("source", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("company", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("posting_id", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("title", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("url", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("ingest_date", "DATE", mode="REQUIRED"),
    bigquery.SchemaField("payload", "JSON", mode="REQUIRED"),
]


def ensure_table(client: bigquery.Client, dataset: str, location: str) -> bigquery.Table:
    dataset_ref = bigquery.Dataset(f"{client.project}.{dataset}")
    dataset_ref.location = location
    client.create_dataset(dataset_ref, exists_ok=True)

    table = bigquery.Table(f"{client.project}.{dataset}.{TABLE}", schema=SCHEMA)
    table.time_partitioning = bigquery.TimePartitioning(field="ingest_date")
    return client.create_table(table, exists_ok=True)


def load_day(client: bigquery.Client, table: bigquery.Table, path: Path, day: date) -> int:
    """Replace the partition for `day` with the content of `path`; return the rows loaded."""
    config = bigquery.LoadJobConfig(
        schema=SCHEMA,
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        time_partitioning=bigquery.TimePartitioning(field="ingest_date"),
    )
    partition = f"{table.project}.{table.dataset_id}.{table.table_id}${day:%Y%m%d}"
    with path.open("rb") as file:
        job = client.load_table_from_file(file, partition, job_config=config)
    return job.result().output_rows


def main() -> None:
    parser = argparse.ArgumentParser(prog="ingest.load", description="Load a day into BigQuery.")
    parser.add_argument("--day", type=date.fromisoformat, default=datetime.now(UTC).date())
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()

    path = args.data_dir / "postings" / f"{args.day.isoformat()}.ndjson.gz"
    if not path.exists():
        parser.error(f"{path} not found, run `python -m ingest` first")

    location = os.environ.get("BQ_LOCATION", "EU")
    client = bigquery.Client(project=os.environ["GCP_PROJECT_ID"], location=location)
    table = ensure_table(client, os.environ.get("BQ_RAW_DATASET", "raw"), location)
    rows = load_day(client, table, path, args.day)
    print(f"loaded {rows} rows into {table.full_table_id or table.table_id} for {args.day}")


if __name__ == "__main__":
    main()
