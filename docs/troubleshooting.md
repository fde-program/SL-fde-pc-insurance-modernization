# Troubleshooting and ownership

## The app does not start

1. Confirm `python3 --version` is 3.12 or newer and `uv --version` works.
2. Run `uv sync --locked --group dev` from the repository root.
3. Reset local data with `uv run python -m scripts.reset_db`.
4. Start on the documented loopback listener: `uv run python run.py`.
5. Confirm identity before browsing: `curl -s http://127.0.0.1:8765/api/health` must report `"status":"ok"` and `juniper-vale-loss-desk`.

## A form returns 403

Check the selected role first. If the role should have authority, reload the page before resubmitting so the actor-bound CSRF token matches the current cookie. The role matrix is in `docs/roles-and-security.md`.

## The seed looks stale

Run the reset command. The local database under `.local/` is disposable and ignored by Git; a reset also clears the outbox dispatch ledger. Never replace committed seed definitions with real data.

## A mirror import was rejected

That is usually the importer doing its job. Check the reason on the System evidence quarantine log or `mirror_import_rejects`: stale and gapped sequences reject the whole file, and sequence order cannot be skipped. The recovery rules and all three reproducible pressures are in `docs/operations.md`.

## The outbox shows a pending instruction after a dispatch

The dispatcher was interrupted between the ledger append and the status update (or you ran `--crash-after`). Re-run `uv run python -m scripts.dispatch_outbox`; the duplicate ledger line it produces is expected, and consumers dedupe on `instructionId` (ADR 0005).

## A v1 bridge call returns 409

The same `submissionId` was already accepted with different content. The original claim stands; the conflict is audited as `fnol_v1.conflict`. Do not change the acknowledgement shape to "fix" this: the wire contract is frozen (ADR 0004) and pinned by `tests/test_fnol_v1.py`.

## The claim summary says "AI summary unavailable"

The basic summary (not AI) is showing. The page is safe to use; every line still cites its record. Find the claim's line on the `app.claim_summary` logger:

- `reason=no_key`, `no_gateway`, `timeout`, `http_error`, `empty` or `error`: the model was not reached or gave nothing usable. Check that `.env` in the repo root sets `FDE_GATEWAY_BASE_URL` and `FDE_GATEWAY_KEY` (restart after changing it), that the app was started with `uv run python run.py`, that the key has not expired and may call `us.amazon.nova-lite-v1:0`, and that the network allows HTTPS to the gateway within about 8 seconds.
- `reason=truncated` or `stopped`: Bedrock answered but did not finish, so none of the answer was read. `truncated` means it hit the output token limit; if it recurs, the evidence on that claim may need a larger `MODEL_MAX_TOKENS` (summary) or `MAX_OUTPUT_TOKENS` (question). `stopped` usually means a Bedrock guardrail or content filter ended the answer.
- `reason=internal_error`: a fault in this application, not the model. Find the WARNING line just before it on the same logger; it names the exception type. Reproduce with the tests rather than by logging the claim text.
- `reason=uncited`, `recommendation` or `unsupported_amount`: the model answered (the line shows its cost) but the output checks rejected it: no line cited a record on the claim, it recommended a decision or payment or judged an amount, or it stated an amount the cited source does not hold or did not plainly report it as an estimate, quote, invoice, receipt, listing, total, limit or deductible. Applying policy wording to the loss ("this loss is covered") counts as `recommendation`. On a claim with unmigrated coverage, saying the loss is not covered also counts. This is the checks doing their job. The same reasons appear on the `app.claim_question` line when "AI answer unavailable" shows under a question.

Reason codes are listed in `docs/operations.md`.

Never paste the key into an issue, a log, or a chat while debugging; check only whether it is set.

## A change altered code shape

- Run tests and lint.
- Run `uv run python -m scripts.check_docs`.
- Update `docs/repository-map.md` if files moved.
- Update the ADR or the limit in `docs/architecture.md` that explains the change.

## Ownership

Use `docs/architecture.md` for code ownership, `docs/roles-and-security.md` for authority, and the honest limits in `docs/architecture.md` before changing a seam. New contributors should start with `README.md`, then `docs/architecture.md`.
