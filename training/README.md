# Synthetic scenario assets

Everything under `training/` is fictional and formative-only. It contains no learner data, scoring key, hidden solution, real client history, or external communication integration.

- `change_requests.json` holds what the client has asked for so far, in her words, rendered in the technical-lead Change Desk. Later asks arrive from the client lead on the FDE program site. Turning an ask into tickets, user stories and acceptance criteria is the engineer's job.
- `stakeholder_threads.json` contains deterministic delayed pushback. A message is available when the supplied elapsed minute is greater than or equal to `available_after_minutes`.
- `evaluation/rag_cases.json` is the visible retrieval-quality starter set. Learners may add cases, but should not optimize only for this small set.

Inspect a thread without sending anything:

```bash
uv run python -m scripts.scenario "Week 1" --elapsed-minutes 45
```

The script prints only committed synthetic messages. It does not persist replies, call a model, or send email.
