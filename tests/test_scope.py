import pytest

from ingest.scope import is_relevant_title


@pytest.mark.parametrize(
    "title",
    [
        "Junior ML Engineer",
        "Data Scientist (H/F)",
        "Associate GenAI Engineer",
        "Ingénieur Données",
        "Research Engineer, LLMs",
        "Ingénieur IA",
        "AI/ML Engineer",
    ],
)
def test_keeps_relevant_titles(title):
    assert is_relevant_title(title)


@pytest.mark.parametrize(
    "title",
    ["Account Executive", "Data Center Technician", "Email Marketing Manager", "HTML Developer"],
)
def test_drops_other_titles(title):
    assert not is_relevant_title(title)
