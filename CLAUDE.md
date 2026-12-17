# Juniper Vale

## Commands
- Install: `uv sync --locked --group dev --python 3.13`
- Run: `uv run python run.py`
- Reset the local database: `uv run python -m scripts.reset_db`
- Embed claim records before a demo: `uv run python -m scripts.embed_claims`
- Lint: `uv run ruff check .`
- Format check: `uv run ruff format --check .`
- Test: `uv run pytest`
- Docs check: `uv run python -m scripts.check_docs`

## Done means
- All four checks pass: lint, format check, tests, docs check.
- Work happens on a branch, never on `main`.

## Things that trip you up
- On Windows, Python 3.15 can't build pyyaml; use Python 3.13.
- Keep `core.autocrlf false`; line-ending changes break the hash checks in tests/test_handoff.py.
- tests/test_handoff.py hashes the ADRs, the handoff JSON and four test files; editing them means updating the hashes in handoff/payments-insurance-evidence.json.
- A generation-1 coverage limit of 0 means "not migrated, check Polaris", never $0. Read coverage only through app/legacy/coverage.py.
- DeterministicSummaryGateway in app/modernization/local_baseline.py is a placeholder, not a model.

## Decisions
- Humans decide claims (docs/adr/0002). Model output never recommends approve, deny or an amount; it states uncertainty.
- Policyholder name, address and AS400-* case references never go to a model or a log.
- JVM-CL-250902's coverage record holds no dwelling limit: say plainly the records don't hold it, and never fill it in or cite [COVERAGE] for a figure. An amount its policy document prints may be quoted exactly, only with the app's label "from policy document <ID>, <passage>: not the recorded coverage; an adjuster checks it before use" and the passage link, never as coverage or a decision (docs/adr/0006).
- An answer line citing a policy passage quotes it word for word in quotation marks, and the quote must be in that passage (ticket 10).
- Every summary line cites its evidence number; coverage lines cite the coverage snapshot, and 'missing' lines with no evidence cite the evidence register.
- With no FDE gateway key, the labeled local fallback runs. Tests never need a key and never load `.env`.
- Bedrock calls go through the FDE gateway. Its key (`FDE_GATEWAY_KEY`) lives only in the git-ignored `.env`, which only `run.py` and `scripts/embed_claims.py` load. Never open or print `.env`, and never put the key in a commit, a log or a chat.

# Compact instructions
Keep the current task, files changed, and failing tests with their errors. Drop dead ends.
