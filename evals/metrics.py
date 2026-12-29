"""Field-level scores for extracted requirements.

Every field becomes a set of items, and "nothing stated" becomes the empty set. One definition of
precision, recall and F1 then covers all fields, and a model gets no credit for answering
"not stated", which is the right answer most of the time.
"""

import re
from collections.abc import Hashable, Mapping
from dataclasses import dataclass
from typing import Any

from extractor.schema import JobRequirements

FIELDS = list(JobRequirements.model_fields)

# Two spellings of one technology are the same answer. Fixed before any model was scored.
_SAME_TOOL = {
    "googlecloud": "gcp",
    "googlecloudplatform": "gcp",
    "amazonwebservices": "aws",
    "golang": "go",
    "k8s": "kubernetes",
    "postgres": "postgresql",
    "sklearn": "scikitlearn",
    "otel": "opentelemetry",
    "modelcontextprotocol": "mcp",
}


@dataclass
class Score:
    correct: int = 0  # items in both the answer and the gold label
    wrong: int = 0  # items only in the answer
    missed: int = 0  # items only in the gold label
    exact: int = 0  # posts where the whole field is right, empty fields included
    posts: int = 0

    @property
    def precision(self) -> float:
        return _ratio(self.correct, self.correct + self.wrong)

    @property
    def recall(self) -> float:
        return _ratio(self.correct, self.correct + self.missed)

    @property
    def f1(self) -> float:
        return _ratio(2 * self.correct, 2 * self.correct + self.wrong + self.missed)

    @property
    def exact_rate(self) -> float:
        return _ratio(self.exact, self.posts)


def _ratio(part: int, whole: int) -> float:
    return part / whole if whole else 0.0


def tool_name(name: str) -> str:
    """One spelling per technology: "Apache Spark" and "spark", "Node.js" and "NodeJS"."""
    name = re.sub(r"\(.*\)$", "", name.casefold()).strip()
    compact = re.sub(r"[\s_-]", "", name)
    if compact in _SAME_TOOL:
        return _SAME_TOOL[compact]
    name = re.sub(r"^(apache|amazon|aws|google|microsoft)\s+", "", name)
    name = re.sub(r"[\s_-]", "", name)
    return re.sub(r"(?<=\w)\.?js$", "", name) or name


def as_items(value: Any) -> set[Hashable]:
    if value is None or value == "not_stated":
        return set()
    if isinstance(value, list):
        return {" ".join(item.casefold().split()) for item in value}
    if isinstance(value, Mapping):
        return {tuple(sorted(value.items()))}  # a salary is right only if all its parts are
    return {value}


def field_items(record: Mapping[str, Any], field: str) -> set[Hashable]:
    if field == "tech_stack":
        return {tool_name(tool) for tool in record[field]}
    return as_items(record[field])


def score(gold: Mapping[str, dict], predicted: Mapping[str, dict]) -> dict[str, Score]:
    """Compare answers by posting key. A post with no valid answer counts as fully missed."""
    scores = {field: Score() for field in FIELDS}

    for key, expected in gold.items():
        answer = predicted.get(key)
        for field, total in scores.items():
            want = field_items(expected, field)
            got = field_items(answer, field) if answer else set()
            total.correct += len(want & got)
            total.wrong += len(got - want)
            total.missed += len(want - got)
            total.exact += answer is not None and want == got
            total.posts += 1
    return scores


def macro_f1(scores: Mapping[str, Score]) -> float:
    """Average F1 over the fields, so that a rare field weighs as much as a frequent one."""
    return sum(item.f1 for item in scores.values()) / len(scores)
