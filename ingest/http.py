"""HTTP GET with a polite pace, retries, and a one-file-per-board daily cache."""

import gzip
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

USER_AGENT = "jobradar/0.1 (job postings research)"
RETRY_STATUSES = {429, 500, 502, 503, 504}


class PoliteClient:
    """Waits between requests and backs off when a server is busy. Use one per source."""

    def __init__(
        self,
        min_interval: float = 0.5,
        max_attempts: int = 3,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        # Lever can take 30 s to answer for a single board, hence the long read timeout.
        self._http = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(90, connect=15),
            transport=transport,
        )
        self._min_interval = min_interval
        self._max_attempts = max_attempts
        self._sleep = sleep

    def get_json(self, url: str) -> Any:
        for attempt in range(1, self._max_attempts + 1):
            last_attempt = attempt == self._max_attempts
            self._sleep(self._min_interval)
            try:
                response = self._http.get(url)
            except httpx.TransportError:
                if last_attempt:
                    raise
                self._sleep(2**attempt)
                continue
            if response.status_code in RETRY_STATUSES and not last_attempt:
                self._sleep(_retry_delay(response, attempt))
                continue
            response.raise_for_status()
            return response.json()
        raise AssertionError("unreachable: the last attempt returns or raises")


def _retry_delay(response: httpx.Response, attempt: int) -> float:
    retry_after = response.headers.get("Retry-After", "")
    return min(float(retry_after), 60) if retry_after.isdigit() else 2**attempt


def cached(path: Path, fetch: Callable[[], Any]) -> Any:
    """Return the JSON saved at `path`, calling `fetch` and saving it first if missing."""
    if path.exists():
        with gzip.open(path, "rt", encoding="utf-8") as file:
            return json.load(file)
    body = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Write then rename, so an interrupted run never leaves a half-written cache file.
    partial = path.with_suffix(".partial")
    with gzip.open(partial, "wt", encoding="utf-8") as file:
        json.dump(body, file, ensure_ascii=False)
    partial.replace(path)
    return body
