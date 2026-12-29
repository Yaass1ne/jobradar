# Evaluation

- `gold_keys.txt`: the 200 frozen test posts (160 in scope, 40 elsewhere). Never train on them.
  `exclude_gold` also removes the same job in another city and any post that reuses a gold text.
- `review.py`: local page to check each draft label by hand.
- `metrics.py`: precision, recall and F1 per field. "Not stated" earns no F1 credit, because it is
  the right answer most of the time and would inflate the score.

```
uv run --group extractor python -m evals.review DRAFT.jsonl [SECOND.jsonl]
uv run --group extractor python -m evals.run PREDICTIONS.jsonl
```

**Known bias:** gold labels start from a model's draft, which can favour that model in the
comparison. Fields where two different models disagree must therefore be confirmed one by one.

Spelling variants of one technology ("Postgres" and "PostgreSQL", "Apache Spark" and "Spark") count as
the same answer, for every model. This rule was fixed on 29 Dec 2026, before any model was scored.
