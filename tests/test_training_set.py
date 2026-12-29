import json

from extractor.prompt import Post
from extractor.training_set import as_example, clean

LABEL = {
    "seniority": "mid",
    "min_years_experience": 3,
    "required_languages": ["en", "en"],
    "visa_sponsorship": "not_offered",
    "work_mode": "remote",
    "remote_countries": ["FR"],
    "tech_stack": ["Python", "python", "Rust"],
    "salary": {"min_amount": None, "max_amount": None, "currency": "EUR", "period": "year"},
}


def post(text):
    return Post("k", "ML Engineer", "acme", "Paris", None, None, text)


def test_claims_without_support_in_the_post_are_removed():
    fixed, changed = clean(post("We use Python."), LABEL)
    assert fixed["visa_sponsorship"] == "not_stated"
    assert fixed["min_years_experience"] is None
    assert fixed["salary"] is None
    assert fixed["required_languages"] == ["en"]
    assert fixed["tech_stack"] == ["Python"]
    assert "seniority" not in changed and "tech_stack" in changed


def test_supported_claims_are_kept():
    text = "Three years with Python and Rust. We cannot sponsor visas."
    fixed, _ = clean(post(text), LABEL)
    assert fixed["visa_sponsorship"] == "not_offered"
    assert fixed["min_years_experience"] == 3
    assert fixed["tech_stack"] == ["Python", "Rust"]


def test_countries_only_make_sense_for_remote_jobs():
    fixed, _ = clean(post("x"), LABEL | {"work_mode": "hybrid"})
    assert fixed["remote_countries"] == []


def test_example_answer_is_the_json_we_expect_back():
    fixed, _ = clean(post("Python"), LABEL)
    example = as_example(post("Python"), fixed)
    assert json.loads(example["completion"][0]["content"]) == fixed


def test_skills_and_the_companys_own_product_are_not_technologies():
    label = LABEL | {"tech_stack": ["Python", "Debugging", "Acme platform", "Go"]}
    text = post("Python, Go and debugging on the Acme platform.")
    fixed, _ = clean(text, label, {"python": True, "debugging": False})
    assert fixed["tech_stack"] == ["Python", "Go"]
