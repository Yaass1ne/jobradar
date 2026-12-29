import json

import httpx
import pytest
from langfuse.openai import OpenAI
from pydantic import ValidationError

from extractor.__main__ import pending, read_done
from extractor.extract import extract
from extractor.prompt import Post
from extractor.schema import JobRequirements

POST = Post("k1", "Junior ML Engineer", "acme", "Paris", None, "€45K - €55K", "Build models.")
ANSWER = {
    "seniority": "junior",
    "min_years_experience": None,
    "required_languages": ["en"],
    "visa_sponsorship": "not_stated",
    "work_mode": "hybrid",
    "remote_countries": [],
    "tech_stack": ["Python"],
    "salary": {"min_amount": 45000, "max_amount": 55000, "currency": "EUR", "period": "year"},
}


def client_answering(content: str, requests: list) -> OpenAI:
    def handler(request):
        requests.append(json.loads(request.content))
        message = {"role": "assistant", "content": content}
        choice = {"index": 0, "finish_reason": "stop", "message": message}
        body = {"id": "x", "object": "chat.completion", "created": 0, "model": "m"}
        return httpx.Response(200, json=body | {"choices": [choice]})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    return OpenAI(api_key="test", base_url="https://x.test", http_client=http_client)


def test_prompt_shows_known_fields_and_hides_missing_ones():
    text = POST.as_prompt()
    assert "Salary: €45K - €55K" in text
    assert "Workplace" not in text
    assert text.endswith("Build models.")


def test_extract_returns_a_checked_result():
    requests = []
    result = extract(client_answering(json.dumps(ANSWER), requests), POST)
    assert result.model_dump() == ANSWER
    assert requests[0]["response_format"]["json_schema"]["strict"] is True


def test_extract_rejects_an_answer_outside_the_schema():
    bad = json.dumps(ANSWER | {"seniority": "rockstar"})
    with pytest.raises(ValidationError):
        extract(client_answering(bad, []), POST)


def test_every_field_is_required():
    schema = JobRequirements.model_json_schema()
    assert set(schema["required"]) == set(schema["properties"])
    assert schema["additionalProperties"] is False


def test_finished_posts_are_skipped(tmp_path):
    path = tmp_path / "out.jsonl"
    assert read_done(path) == set()
    path.write_text('{"posting_key": "k1"}\n', encoding="utf-8")
    other = Post("k2", "Data Engineer", "acme", None, None, None, "x")
    assert pending([POST, other], read_done(path), limit=5) == [other]
