# Operations runbook

Three inherited integrations create reproducible operational pressure. Every
case below is deterministic and local; nothing contacts a network. The only
network call in the app is the optional claim summary model, described at the end.
The technical-lead **System evidence** page is the first screen for all of them.

## Pressure 1: duplicate and conflicting intake (FNOL bridge v1)

Reproduce:

```bash
uv run python -m scripts.pressure surge
```

This replays the recorded wind-event traffic through the real
`POST /api/v1/fnol` contract into the same database the UI reads: an accepted
submission, an exact bridge retry, a payload-drift second call, an expired
policy, a retired cause code, and an ISO date from a misconfigured modern
client.

| Layer | What it is here |
| --- | --- |
| Trigger | The partner bridge retries and replays `submissionId`s out of order; one retry carries changed content. |
| Masking condition | Exact replays answer `DUPLICATE` with the original claim, so queue counts look normal and nobody notices retries. |
| Symptom | A `409 CONFLICT PAYLOADDRIFT` and an `fnol_v1.conflict` audit row: the drifted second call for `RB-7731` reports worse damage than the accepted claim records. |
| Evidence | System evidence bridge card (`duplicate retries`, `conflicts`), `fnol_submissions` counters, audit log, new `JVM-CL-*` rows in the claim register. |

Open decision: who reviews a drifted second call, and
through which state?

## Pressure 2: stale, gapped, and quarantined mirror extracts (Polaris)

Reproduce:

```bash
uv run python -m scripts.mirror_import fixtures/polaris/extract_0041.psv   # stale -> rejected
uv run python -m scripts.mirror_import fixtures/polaris/extract_0042.psv   # recorded -> idempotent
uv run python -m scripts.mirror_import fixtures/polaris/extract_0043.psv   # applies, quarantines 1 row
```

| Layer | What it is here |
| --- | --- |
| Trigger | Polaris ships nightly files that can arrive late, twice, or malformed (extract 0043 line 5 has month 13). |
| Masking condition | Claims validate against the coverage frozen at first notice, so a stale or cancelled mirror changes nothing visible on open claims. |
| Symptom | Extract 0043 cancels `JVM-HO-19307`: its open claim `JVM-CL-260016` shows a mirror-divergence note while new FNOL against the policy fails `NOPOLICY`; the quarantine log carries the rejected row. |
| Evidence | System evidence mirror card and quarantine log, `mirror_extracts`, `mirror_import_rejects`, policy pages showing status and `mirror_updated_at`. |

Recovery rule: sequences are contiguous. After a rejected night, re-request the
missing file from Polaris operations; the importer will not skip.

## Pressure 3: interrupted payment dispatch (outbox)

Reproduce (needs at least one PENDING instruction — approve a
`READY_DECISION` claim first):

```bash
uv run python -m scripts.dispatch_outbox --crash-after 1   # exits 70 mid-window
uv run python -m scripts.dispatch_outbox                   # resumes cleanly
```

| Layer | What it is here |
| --- | --- |
| Trigger | The dispatcher dies after appending the ledger line and before marking the row `DISPATCHED`. |
| Masking condition | The ledger already holds the instruction, so reading the ledger alone suggests delivery succeeded. |
| Symptom | The row is still `PENDING` with an incremented `dispatch_attempts`; the resumed run appends a second ledger line for the same `instructionId`. |
| Evidence | System evidence outbox card, `payment_instructions`, duplicate line in `.local/outbox-dispatch.log` (compare `attempt` values). |

Contract: delivery is at-least-once and consumers dedupe on `instructionId`.
See ADR 0005; the ledger file is a broker stand-in, not Kafka.

## Claim summary model (optional)

The claim page summary uses Amazon Bedrock, through the FDE gateway, only
when a key is present. `uv run python run.py` reads these from the git-ignored
`.env` file in the repo root; a value already set in the shell wins:

| Variable | Meaning |
| --- | --- |
| `FDE_GATEWAY_BASE_URL` | The gateway's HTTPS address. Calls go to `/bedrock/model/<model ID>/converse` under it. |
| `FDE_GATEWAY_KEY` | FDE gateway key, sent as a Bearer token. Keep it in `.env` only, never in a commit, a log, or a chat. |

The app does not use `AWS_BEARER_TOKEN_BEDROCK`, so an old AWS key is never sent
to the gateway.

The model is `us.amazon.nova-lite-v1:0` through the Converse API, with a
timeout of about 8 seconds. Without the key, the labeled local fallback runs and
the page shows "AI summary unavailable. Showing the basic summary (not AI)."

Each summary writes one log line on the `app.claim_summary` logger:

```text
claim_summary claim=JVM-CL-260014 model=us.amazon.nova-lite-v1:0 cost_usd=0.000108 fallback=False reason=none
```

Each "Ask about this claim" question writes one line on the `app.claim_question`
logger, never including the question or the answer. Without a key it reads:

```text
claim_question claim=JVM-CL-260014 model=keyword-retriever cost_usd=0.000000 fallback=True reason=no_key
```

With a key, `model` is the Bedrock model and `cost_usd` the estimated cost, as above.

Each search (one per question, and one per call to the retrieval endpoint) writes
one line on the `app.claim_search` logger:

```text
claim_search claim=JVM-CL-260014 mode=meaning cost_usd=0.00000020 reason=none
```

`mode` is `meaning` (Titan Text Embeddings V2 through the FDE gateway) or `words`
(whole-word matching, not AI); `reason` says why words were used. The first search
on a claim embeds its notes and policy passages, so it costs more and takes longer.
After that only the question, and any new or changed record, is embedded. The
vectors are in `.local/embeddings.db`, which can be deleted at any time.

The FDE gateway limits how fast calls can be sent. A claim's first search sends
about 25 at once and can go over that limit: it then shows word matches with
`reason=http_error`. What was embedded is kept, so asking again after a minute
picks up where it stopped. To avoid that, embed the records ahead of time.

### Before a demo

```bash
uv run python -m scripts.embed_claims
```

This embeds the evidence notes and policy passages of every claim in the local
database, one call every 4 seconds, and waits when the gateway asks it to. It
needs the FDE gateway key in `.env`. Allow about 10 minutes the first time;
records already in `.local/embeddings.db` are skipped, so a rerun takes seconds.
You can stop it and run it again: it carries on where it left off. It prints
claim numbers, counts and cost only.

Run it again after adding claims or evidence, changing policy documents, or
deleting the cache file. Resetting the database doesn't clear the cache.

### Caller-worded cases

```bash
uv run python -m scripts.caller_cases                    # no key: word matches
uv run --env-file .env python -m scripts.caller_cases    # with the FDE gateway key
```

This asks every question in `training/evaluation/caller_cases.json` and prints one
line per case: PASS or MISS, the search mode, what came back first, the rank of
each expected section, and why a MISS missed. Totals come last. It runs apart from
the tests, in a throwaway database. A MISS is a finding and leaves the exit code at
0; a figure shown on a claim with unmigrated coverage fails the run with exit code 1,
unless it is a labelled quote of its one cited passage or in the labelled wording listed
under the answer (ticket 9).

The script never loads `.env` itself, so a plain run makes no paid call. With the
key it makes one model call and one question embedding per case, waits 4 seconds
before each call, and waits and retries when the gateway says it is too busy; the first run also embeds the documents that aren't in
`.local/embeddings.db` yet. `--only item-01 water-02` runs just those cases. The totals end with the estimated cost
of every model and embedding call the run made, from the prices in
`app/modernization/bedrock.py`; check it against the key's daily spending limit.

For a rejected answer the line names each check that failed, what the line cited and,
for policy wording, why it was not a plain report, for example
`applies_to_loss/policy/names_this_claim`. These are fixed codes: the answer itself is
never printed. PASS doesn't mean an AI answer is right: read the answer.
Review notes and decisions on each MISS are in
[ticket 7b](tickets/week2-07b-caller-report.md#misses-and-decisions).

### Why the fallback ran

`reason` says why the fallback ran, as a short code and never the answer text:

| Reason | Meaning |
| --- | --- |
| `none` | The model's answer passed the checks and is shown. |
| `no_key` | No FDE gateway key was set when the app started (or it has since been removed). |
| `no_gateway` | There is a key, but `FDE_GATEWAY_BASE_URL` is missing or is not an HTTPS address. Nothing was sent. |
| `timeout` | Bedrock did not answer within about 8 seconds. |
| `http_error` | The gateway or Bedrock refused the call (for example an expired key) or could not be reached. |
| `truncated` | Bedrock stopped at the output token limit (`stopReason` `max_tokens`), so the answer may be cut off mid-line; none of it is read. |
| `stopped` | Bedrock stopped for any other reason than finishing (`stopReason` not `end_turn` or `stop_sequence`, for example a guardrail or content filter); none of the answer is read. |
| `empty` | Bedrock answered with no text. |
| `uncited` | The answer had no line citing a record on this claim. |
| `recommendation` | The answer gave a casual all-clear ("you're fine", "no problem"), used a decision or payment word outside a plain statement of the claim's own recorded status (for example "the evidence supports approval"), offered a figure as the claim's amount, or judged an amount (for example "reasonable" or "worth"). |
| `unsupported_amount` | The answer stated a figure its cited source does not hold, stated money without reporting it as its source's estimate, quote, invoice, receipt, listing or total (or a limit or deductible citing the coverage snapshot), or, on coverage that was not migrated, gave a coverage figure or said the loss is not covered. |
| `misquoted` | Ask about this claim only: a line citing a policy passage didn't quote it word for word in quotation marks (`not_quoted`), quoted words the cited passage doesn't hold (`quote_not_in_passage`), or added more than a short lead-in to its quote (`words_outside_quote`). Ticket 10. |
| `no_evidence` | Summary only: the claim has no evidence, so no model was called. |
| `error` | Bedrock's response could not be read (not JSON, or no `stopReason` or answer text), or the local baseline itself failed. |
| `internal_error` | A fault in this application rather than the model, such as a broken output check. A WARNING line on the same logger names the exception type only (for example `model answer fell back on an unexpected KeyError`), never its message. |

A non-zero `cost_usd` with `fallback=True` means Bedrock answered and was paid for, and the output checks rejected the answer; `reason` says which check.

All three loggers print at INFO when the app is started with `uv run python run.py`.
A question re-renders the claim page, so it also rebuilds the summary: two model
calls and one embedding call per question until summaries are cached.

Cost is estimated from the token counts Bedrock returns, using the per-1,000-token
prices in `app/modernization/bedrock.py`. The embedding price there records its
region and the date it was checked. Confirm the summary model's prices against the current
Bedrock pricing page for your region before reporting spend.

## Reset

`uv run python -m scripts.reset_db` recreates the database and clears the
dispatch ledger. Fixtures under `fixtures/` are committed and never mutated by
the scripts.
