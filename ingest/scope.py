"""Broad role filter on job titles, applied before loading to stay inside BigQuery's free tier.

It is meant to let too much through rather than too little: dbt does the precise filtering.
"""

import re

_ROLE = re.compile(
    r"""
    \b(
        machine\s+learning | deep\s+learning | ml | mlops | llm s? | llmops | nlp | gen\s?ai
      | ai | ia | artificial\s+intelligence | intelligence\s+artificielle
      | computer\s+vision | reinforcement\s+learning
      | data (?! \s* -? \s* cent(er|re)) | donn[ée]es | analytics
      | applied\s+scientist | research\s+(scientist|engineer)
    )\b
    """,
    re.IGNORECASE | re.VERBOSE,
)


def is_relevant_title(title: str) -> bool:
    return _ROLE.search(title) is not None
