import re

from extractor.local_prompt import LOCAL_SYSTEM_PROMPT, strict_schema
from extractor.schema import JobRequirements


def test_prompt_describes_every_field_and_choice():
    for name, field in JobRequirements.model_json_schema()["properties"].items():
        assert f"- {name}: " in LOCAL_SYSTEM_PROMPT
        assert all(choice in LOCAL_SYSTEM_PROMPT for choice in field.get("enum", []))


def test_strict_schema_only_allows_codes_and_leaves_the_shared_schema_alone():
    pattern = strict_schema()["properties"]["required_languages"]["items"]["pattern"]
    assert re.search(pattern, "en") and not re.search(pattern, "Python")
    shared = JobRequirements.model_json_schema()["properties"]["required_languages"]["items"]
    assert "pattern" not in shared
