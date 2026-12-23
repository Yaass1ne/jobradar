# jobradar

Pulls job postings from public job-board APIs every day, extracts their real requirements with a
fine-tuned small LLM, and matches them to a CV.

**Status:** early development. Results will be published here once they are measured.

## Development

Requires [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run ruff check .
uv run pytest
```
