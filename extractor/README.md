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

## Fine-tuning: why and how

A small model that has seen many solved examples can learn this one task without the long
instructions a general model needs, and it can run for free. The steps:

1. `training_posts.py` collects posts, leaving out every gold post and near-copies of them.
2. `kaggle/label` labels them on Kaggle with Qwen3-14B (reasoning on).
3. `python -m extractor.tech_terms --labels FILES` sorts the labelled tech terms into real
   technologies and general skills, because the labelling model mixes the two.
4. `python -m extractor.training_set --labels FILES` removes claims that the post does not support
   and writes the training and validation files.
5. `kaggle/train` trains a LoRA adapter for Qwen2.5-1.5B on two free T4 GPUs.

The training labels are made by a model and only checked by rules. Quality is measured elsewhere, on
the 200 gold posts checked by a person (`evals/`).

## Valid answers: base vs fine-tuned

`kaggle/predict` asks both models the same question about the 200 gold posts. An answer is valid when
it is complete JSON that fits the schema. This is **not** accuracy, which needs the checked labels.

| Longest technology list allowed | Qwen2.5-1.5B | Fine-tuned |
|---|---|---|
| no limit | 123 / 200 | 199 / 200 |
| 60 items | 197 / 200 | 200 / 200 |

Without a limit, the base model often repeats technologies until it runs out of tokens. The limit
hides most of that, but 74 of its valid answers still fill all 60 places (fine-tuned: 1). Accuracy
will be measured with the limit, which is the fairer setup for the base model.
