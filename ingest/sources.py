"""One small adapter per job-board API: which URL to call, and where the key fields are."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from ingest.models import RawPosting

Job = dict[str, Any]


@dataclass(frozen=True)
class Source:
    name: str
    url_template: str
    list_jobs: Callable[[Any], list[Job]]
    title_key: str
    url_key: str

    def url(self, board: str) -> str:
        return self.url_template.format(board=board)

    def parse(self, body: Any, board: str, ingest_date: date) -> list[RawPosting]:
        return [
            RawPosting(
                source=self.name,
                company=board,
                posting_id=str(job["id"]),
                title=job[self.title_key].strip(),
                url=job[self.url_key],
                ingest_date=ingest_date,
                payload=job,
            )
            for job in self.list_jobs(body)
        ]


ASHBY = Source(
    name="ashby",
    url_template="https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true",
    # Unlisted jobs are reachable by direct link only, so we leave them out.
    list_jobs=lambda body: [job for job in body["jobs"] if job.get("isListed", True)],
    title_key="title",
    url_key="jobUrl",
)

GREENHOUSE = Source(
    name="greenhouse",
    url_template="https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true",
    list_jobs=lambda body: body["jobs"],
    title_key="title",
    url_key="absolute_url",
)

LEVER = Source(
    name="lever",
    url_template="https://api.lever.co/v0/postings/{board}?mode=json",
    list_jobs=lambda body: body,
    title_key="text",
    url_key="hostedUrl",
)

SOURCES = {source.name: source for source in (ASHBY, GREENHOUSE, LEVER)}
