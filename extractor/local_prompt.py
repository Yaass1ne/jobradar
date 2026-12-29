"""The prompt for open models we run ourselves.

Groq's hosted models follow the JSON schema sent with the request. In vLLM the schema only limits
which tokens can be written: the model never reads it. So its rules must also be in the prompt.
"""

from typing import Any

from extractor.prompt import SYSTEM_PROMPT
from extractor.schema import JobRequirements

EXTRA_RULES = """\
Common mistakes to avoid:
- Many posts state no seniority. If neither the title nor the text names a level, answer \
"not_stated"; do not assume "senior" because the job sounds demanding. Staff, principal, manager, \
head and director are "lead", even with "senior" in the same title.
- If no number of years is written, min_years_experience is null, never 0.
- Languages are two-letter codes of human languages ("en"), never names or programming languages.
- Countries are two-letter codes ("US"), never names, cities or regions.
- If the post does not say how much office presence is expected, work_mode is "not_stated".
- tech_stack must be complete: go through the whole post and include every named technology, also \
those in long lists, in brackets or marked as a plus.
- Read to the end: salary and visa information is often in the last paragraphs.
"""


def describe_fields(schema: dict[str, Any]) -> str:
    lines = []
    for name, field in schema["properties"].items():
        choices = f"one of {', '.join(field['enum'])}. " if "enum" in field else ""
        lines.append(f"- {name}: {choices}{field.get('description', '')}".rstrip())
    return "\n".join(lines)


LOCAL_SYSTEM_PROMPT = f"""\
{SYSTEM_PROMPT}
{EXTRA_RULES}
Answer with one JSON object with exactly these fields:
{describe_fields(JobRequirements.model_json_schema())}
A salary is an object with min_amount, max_amount, currency and period (hour, day, month or year).
"""


def strict_schema() -> dict[str, Any]:
    """The schema used to constrain the output, with codes limited to two letters."""
    schema = JobRequirements.model_json_schema()
    schema["properties"]["required_languages"]["items"]["pattern"] = "^[a-z]{2}$"
    schema["properties"]["remote_countries"]["items"]["pattern"] = "^[A-Z]{2}$"
    return schema
