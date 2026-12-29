import json

import pytest
from pydantic import ValidationError

from evals.metrics import FIELDS, macro_f1, score, tool_name
from evals.review import disagreements, save_label

BASE = {
    "seniority": "junior",
    "min_years_experience": 2,
    "required_languages": ["en"],
    "visa_sponsorship": "not_stated",
    "work_mode": "remote",
    "remote_countries": ["FR"],
    "tech_stack": ["Python", "SQL"],
    "salary": {"min_amount": 40000, "max_amount": 50000, "currency": "EUR", "period": "year"},
}


def test_perfect_answer_scores_one_where_something_is_stated():
    scores = score({"a": BASE}, {"a": BASE})
    assert scores["tech_stack"].f1 == scores["salary"].f1 == 1
    # Nothing to find in this field: exact match is right, but F1 gives no free credit.
    assert scores["visa_sponsorship"].exact_rate == 1
    assert scores["visa_sponsorship"].f1 == 0


def test_partial_list_and_letter_case():
    answer = BASE | {"tech_stack": ["python", "Java"]}
    tech = score({"a": BASE}, {"a": answer})["tech_stack"]
    assert (tech.precision, tech.recall, tech.f1, tech.exact_rate) == (0.5, 0.5, 0.5, 0)


def test_a_missing_answer_counts_as_missed():
    scores = score({"a": BASE, "b": BASE}, {"a": BASE})
    assert scores["seniority"].recall == 0.5
    assert scores["visa_sponsorship"].exact_rate == 0.5
    assert 0 < macro_f1(scores) < 1


def test_disagreements_ignore_order_and_case():
    other = BASE | {"tech_stack": ["sql", "PYTHON"], "min_years_experience": 3}
    assert disagreements(BASE, other) == ["min_years_experience"]
    assert disagreements(BASE, None) == []


def test_saving_twice_keeps_the_latest_label(tmp_path):
    path = tmp_path / "labels.jsonl"
    save_label(path, "a", BASE)
    save_label(path, "b", BASE)
    save_label(path, "a", BASE | {"seniority": "mid"})
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [(r["posting_key"], r["requirements"]["seniority"]) for r in records] == [
        ("a", "mid"),
        ("b", "junior"),
    ]


def test_an_invalid_label_is_not_saved(tmp_path):
    with pytest.raises(ValidationError):
        save_label(tmp_path / "labels.jsonl", "a", BASE | {"work_mode": "moon"})
    assert not list(tmp_path.iterdir())


def test_the_page_edits_every_field():
    from evals.review import PAGE

    page = PAGE.read_text(encoding="utf-8")
    assert all(f"  {field}: " in page for field in FIELDS)


def test_spellings_of_one_technology_count_as_the_same():
    pairs = [("Apache Spark", "spark"), ("Node.js", "NodeJS"), ("Google Cloud", "GCP")]
    pairs += [("Postgres", "PostgreSQL"), ("Argo CD", "ArgoCD"), ("Microsoft Azure", "Azure")]
    assert all(tool_name(a) == tool_name(b) for a, b in pairs)


def test_different_technologies_stay_different():
    names = ["C", "C++", "C#", "Java", "JavaScript", "AWS", "Azure", "GCP", "SQL", "MySQL", "R"]
    assert len({tool_name(name) for name in names}) == len(names)


def test_another_spelling_is_not_a_disagreement():
    other = BASE | {"tech_stack": ["PostgreSQL"]}
    assert disagreements(BASE | {"tech_stack": ["Postgres"]}, other) == []
