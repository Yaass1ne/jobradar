import httpx
import pytest

from ingest.http import PoliteClient, cached


def client_answering(*answers):
    """A client whose server gives these answers in order, plus the list of waits it made."""
    remaining = list(answers)
    waits = []

    def handler(request):
        assert "jobradar" in request.headers["User-Agent"]
        answer = remaining.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    client = PoliteClient(
        min_interval=0.5, transport=httpx.MockTransport(handler), sleep=waits.append
    )
    return client, waits


def test_retries_after_429_and_respects_retry_after():
    client, waits = client_answering(
        httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json=[1])
    )
    assert client.get_json("https://x.test") == [1]
    assert waits == [0.5, 7, 0.5]


def test_retries_after_timeout():
    client, _ = client_answering(httpx.ReadTimeout("slow"), httpx.Response(200, json=[1]))
    assert client.get_json("https://x.test") == [1]


def test_does_not_retry_a_missing_board():
    client, waits = client_answering(httpx.Response(404))
    with pytest.raises(httpx.HTTPStatusError):
        client.get_json("https://x.test")
    assert waits == [0.5]


def test_gives_up_after_three_attempts():
    client, _ = client_answering(*[httpx.Response(503)] * 3)
    with pytest.raises(httpx.HTTPStatusError):
        client.get_json("https://x.test")


def test_cache_fetches_only_once(tmp_path):
    calls = []

    def fetch():
        calls.append(1)
        return {"title": "Ingénieur données"}

    path = tmp_path / "ashby" / "acme.json.gz"
    assert cached(path, fetch) == cached(path, fetch) == {"title": "Ingénieur données"}
    assert len(calls) == 1
