# Extractor

Turns a job post into structured requirements (`schema.py`) with a prompted model on Groq. This is
the baseline that the fine-tuned model will be compared against.

```
uv run --group extractor python -m extractor --limit 5
```

Needs `GCP_PROJECT_ID`, `GROQ_API_KEY` and the `LANGFUSE_*` variables in `.env`. Results go to
`data/extractions/`, one file per model and prompt version. Finished posts are skipped, so a run
stopped by the daily API limit can simply be started again.

## Langfuse tracing: why and how

- Every post gives one trace: `extract-requirements` (post in, checked result out) containing
  `generate-requirements` (the raw LLM call with its model, tokens and timing).
- The calls are recorded by importing `OpenAI` from `langfuse.openai` instead of `openai`.
- All posts from one run share a session, so a run can be reviewed as a whole.
- `flush()` at the end matters: traces are sent in the background, and a script can exit first.
