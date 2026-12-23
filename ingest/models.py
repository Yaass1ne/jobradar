"""The one shape every source is converted to before loading."""

from dataclasses import dataclass
from datetime import date
from typing import Any


@dataclass(frozen=True)
class RawPosting:
    """One job post. `payload` is the untouched API object; dbt does the cleaning."""

    source: str
    company: str
    posting_id: str
    title: str
    url: str
    ingest_date: date
    payload: dict[str, Any]
