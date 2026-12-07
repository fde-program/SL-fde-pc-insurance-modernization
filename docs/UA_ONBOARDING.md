# Loss Desk onboarding guide

## Project overview

Juniper Vale Mutual Loss Desk is a fictional, local-only P&C operations brownfield for Weeks 1–5. It is a working inherited modular monolith, not a blank AI demo: policy service can confirm mirrored coverage and record first notice, evidence reviewers can append review outcomes, and adjusters retain the only authority to change claim state or record a decision.

The depth baseline also makes inherited modernization pressure executable:

- two permanent coverage-snapshot generations, including an unmigrated-value sentinel;
- a sequenced Polaris policy mirror with whole-file rejection and row quarantine;
- a signed 2019 FNOL v1 contract with exact-retry replay and payload-drift conflicts;
- a transactional `payment-instruction/v1` outbox with at-least-once restart consequences;
- a paused evidence-checksum backfill and persistent AS400 references.

Learners add provider, retrieval, agent, orchestration, and graph capabilities through existing seams. Those taught solutions remain deliberately unsolved.

- **Runtime:** Python 3.12+, FastAPI, Jinja2, Uvicorn
- **State:** SQLite with deterministic mixed-generation synthetic seed data
- **Interface:** server-rendered HTML, local CSS, and a small progressive JavaScript layer
- **Verification:** Pytest, Ruff, JSON Schema, composed-page Hallmark checks, and contained real-browser acceptance
- **Hard boundary:** no production data, committed credentials, outbound messaging, or live insurance/payments systems; a live model call only behind `ModelGateway` with a short-lived key from the environment

## First 30 minutes

```bash
uv sync --locked --group dev
uv run python -m scripts.reset_db
uv run python run.py
```

Confirm the exact loopback identity before opening it:

```bash
curl -s http://127.0.0.1:8765/api/health
```

Expected:

```json
{"status":"ok","application":"juniper-vale-loss-desk","environment":"synthetic-local","data":"synthetic"}
```

Open `http://127.0.0.1:8765/welcome`, choose **Maya Chen**, inspect policy `JVM-HO-20481`, and follow the journey in `README.md`. Switch roles only through the synthetic role picker; it demonstrates server authorization but is not production authentication.

## Architecture layers

The committed Understand Anything graph organizes 97 analyzed first-party files into ten layers.

### 1. Interface and delivery

`run.py` starts the loopback process. `app/main.py` wires FastAPI, security headers, adapters, repositories, and templates. `app/routes/` translates HTTP into permission checks and service calls; `app/templates/` and `app/static/` render the operational workbench without owning business decisions.

### 2. Domain and workflow authority

`app/domain.py` defines roles, permissions, claim states, and allowed transitions. `app/auth.py` enforces actor and CSRF boundaries. `app/services/claims.py` and `evidence.py` own transactional workflow rules; `app/services/outbox.py` owns the fallible delivery side of an already committed payment instruction.

### 3. Legacy contracts and compatibility

`app/legacy/coverage.py` is the only reader for both snapshot generations. `app/legacy/polaris.py` owns extract sequencing and quarantine. `app/legacy/fnol_v1.py` and `app/routes/api_v1.py` preserve the signed partner contract. `fixtures/` supplies deterministic pressure, not production traffic.

### 4. Persistence and deterministic state

`app/db.py` defines SQLite tables for core work, mirror runs/rejects, FNOL idempotency, payment outbox rows, and backfill ledgers. `app/repositories.py` owns joined reads and write transactions. `app/seed.py` recreates the same mixed-generation state.

### 5. Modernization seams and learner requests

`app/modernization/contracts.py` defines provider-neutral Weeks 1–5 interfaces. `local_baseline.py` contains honest deterministic substitutes. `training/change_requests.json` holds the client's asks in her words, with stakeholder threads and retrieval cases beside them. Working out which workflows an ask touches, and what would prove it done, is the engineer's job.

### 6. Operations and scenario tooling

`scripts/pressure.py`, `mirror_import.py`, and `dispatch_outbox.py` reproduce duplicate/drift, stale/quarantined mirror, and interrupted-delivery cases. `docs/operations.md` explains trigger, masking condition, symptom, evidence, and reset for each.

### 7. Executable verification

`tests/` protects business invariants, direct authorization, CSRF, escaping, persistent legacy shapes, golden FNOL behavior, mirror sequencing, outbox restart behavior, page states, and handoff digests.

### 8. Cross-project engineering evidence

`handoff/example-engineering-evidence.json` is the richer producer contract. `handoff/payments-insurance-evidence.json` is the immutable, domain-light `contractVersion: 1.0` projection that the payments project can validate without running Loss Desk.

### 9. Documentation and decisions

`docs/architecture.md`, `docs/operations.md`, `docs/roles-and-security.md`, and `docs/adr/` define the operating envelope and the decisions learners must not erase accidentally.

### 10. Project contract and configuration

`pyproject.toml`, `README.md`, and `docs/troubleshooting.md` preserve local commands, validation expectations, and architecture-refresh obligations.

## Trace one request through UI, API, and data

Follow first notice of loss:

1. `app/templates/claim_new.html` submits a same-origin form and CSRF token.
2. `app/routes/web.py:create_claim` requires `CREATE_CLAIM` and validates CSRF.
3. `app/services/claims.py:ClaimService.create_claim` validates dates and policy eligibility.
4. The service copies the current policy coverage JSON into an immutable claim snapshot.
5. `app/repositories.py` supplies the transaction created by `app/db.py`.
6. The transaction appends the claim, claim event, and audit record together.
7. `claim_detail.html` renders the snapshot through `app/legacy/coverage.py`, so older and current records remain readable.
8. `tests/test_business_journey.py` and `tests/test_legacy_data.py` protect the normal and inherited cases.

Follow legacy FNOL intake separately:

1. `POST /api/v1/fnol` enters `app/routes/api_v1.py`.
2. `FnolBridgeService.submit` validates `X-Bridge-Key`, the frozen v1 shape, and cause/date mappings.
3. `fnol_submissions` distinguishes exact retry from reuse of `submissionId` with changed payload.
4. A new valid request delegates to the same `ClaimService`, preserving one claim invariant boundary.
5. `tests/test_fnol_v1.py` pins response bytes and conflict behavior.

## Inspect synthetic state and pressure

```bash
sqlite3 .local/loss-desk.db '.tables'
sqlite3 -header -column .local/loss-desk.db \
  'select claim_number,status,legacy_case_ref from claims;'
uv run python -m scripts.pressure surge
uv run python -m scripts.mirror_import fixtures/polaris/extract_0043.psv
uv run python -m scripts.dispatch_outbox --crash-after 1 || test $? -eq 70
uv run python -m scripts.dispatch_outbox
```

Open **System Evidence** as Theo Martin between commands. The local file ledger is intentionally not Kafka, the mirror is fixture-fed, and the bridge is in-process; those limits are part of the learning contract.

## Guided first-days path

1. **Read product truth:** `README.md`, `PRODUCT.md`, `docs/roles-and-security.md`.
2. **Trace startup:** `run.py` → `app/main.py` → routes, services, repositories, SQLite.
3. **Complete one user journey:** policy → first notice → evidence → human decision.
4. **Compare old and current records:** `JVM-CL-250871`, `JVM-CL-250902`, and `JVM-CL-260014`.
5. **Reproduce one pressure:** use `docs/operations.md`; identify trigger, mask, symptom, and recovery before proposing architecture.
6. **Locate learner work:** read the client's ask in `training/change_requests.json`, then find where it lands in `app/modernization/` and the honest limits in `docs/architecture.md`.
7. **Run executable contracts:** lint, format, tests, docs checks, and the focused suite for the boundary you will change.
8. **Make one bounded change:** add a failing acceptance test, change the owning seam, preserve human authority and legacy compatibility, update the documented limits, and refresh the graph/diagrams if architecture meaning changed.
9. **Validate handoff impact:** if evidence or decisions changed, regenerate the payments projection digests and report its exact hash to the consumer owner.

## Complexity hotspots

### `app/legacy/polaris.py`

This is the densest compatibility parser. A change can alter sequence rejection, truncation detection, row quarantine, idempotent replay, policy state, and audit evidence. Start with `tests/test_mirror_import.py`.

### `app/services/claims.py`

Coverage snapshots, lifecycle rules, evidence prerequisites, human decisions, settlement limits, and transactional outbox enqueue meet here. Never split the decision write from its audit/outbox effects without an explicit migration design.

### `app/repositories.py`

UI, APIs, modernization baselines, and System Evidence rely on its joined dictionaries. Preserve parameterized SQL and the transaction ownership boundary.

### `app/legacy/fnol_v1.py`

This module combines external compatibility, signatures, canonical payload hashing, dedupe, drift conflicts, and shared claim creation. Golden tests are the contract.

### `app/services/outbox.py`

The ledger append and database status update intentionally straddle a crash window. “Fixing” the duplicate line without deciding producer/consumer idempotency can hide the lesson rather than solve it.

### `app/routes/web.py` and `app/templates/claim_detail.html`

The largest adapter and most stateful page combine role-specific controls, legacy display, progressive enhancement, errors, and narrow-screen behavior. Keep domain rules in services and rerun browser/page checks after changes.

## Validation and troubleshooting

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
uv run python -m scripts.check_docs
```

Use `docs/troubleshooting.md` for startup and state recovery, `docs/operations.md` for pressure-specific diagnosis, and `docs/roles-and-security.md` when a role can see or mutate the wrong thing. Reset with `uv run python -m scripts.reset_db`; never repair deterministic seed state by editing the database manually and committing the result.

## Graph coverage and freshness

The real Understand Anything core scan, import resolver, structural extractor, batch merger, inline validator, and fingerprint builder were run with `UNDERSTAND_NO_WORKTREE_REDIRECT=1`.

- **Analyzed source commit:** `9e06b3598166a0ebafc910d737bbf0571c339d34`
- **Source content digest:** `72b97639e63e12c5b40ee6a8307323e7936cb66835268e50f99f4a1322152be8`
- **Coverage:** 97 files — 51 code, 26 docs, 13 markup, 7 config
- **Graph:** 244 nodes, 441 edges, 10 layers, 9 guided-tour steps
- **Validation:** zero issues; six expected orphan warnings are package-marker `__init__.py` files with no semantic behavior
- **Details:** `.ua/analysis-report.json` records the complete inventory, tracked exclusions, warnings, and refresh command

The graph binds to the source commit above. `docs/UA_ONBOARDING.md`, `.ua/` outputs, `.archify/` candidates, and `docs/visualizations/` are generated after that source snapshot, so final HEAD equality would be self-referential rather than meaningful. At the baseline, differences after the analyzed commit must be limited to those generated artifacts; any application, fixture, test, configuration, or non-generated documentation change requires a refresh.
