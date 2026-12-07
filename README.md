# Juniper Vale Mutual Loss Desk

A fictional local property-and-casualty policy, claim, and evidence application for solo Weeks 1–5 work. Every organization, person, address, policy, claim, document, event, and message is synthetic.

Loss Desk is a functioning inherited modular monolith, not a blank AI demo. A service representative can confirm coverage and record first notice of loss. Evidence can be appended and reviewed. An adjuster can move a claim through guarded states and record a human decision with a settlement amount. A technical lead can inspect explicit modernization seams, unsolved learner requests, and the operational posture of three inherited integrations: a sequenced Polaris policy mirror, a frozen 2019 FNOL partner bridge contract, and a transactional payment outbox. Claims decided before the fictional 2026-01 migration still carry their AS400-generation coverage snapshots, and the code must accept both generations forever.

## Set up your fork

A fork does not copy the starter repository's branch rules, so add them once before you start work.

1. In your fork, create a `dev` branch from `main`.
2. Open **Settings** › **Rules** › **Rulesets** › **New ruleset** › **New branch ruleset**. Name it `main`, set Enforcement to **Active**, and under target branches choose **Include default branch**.
3. Turn on **Restrict deletions**, **Block force pushes** and **Require a pull request before merging** with 0 required approvals. Leave status checks and code-owner review off until the course adds CI. Press **Create**.
4. Make a second ruleset the same way, named `dev`, targeting **Include by pattern** `dev`.

## Run locally

Requirements: Python 3.12+ and [`uv`](https://docs.astral.sh/uv/). Docker, Node, cloud credentials, model credentials, email, and global installs are not required. The app and its tests run without a model key; a short-lived Amazon Bedrock key in an environment variable is needed only to try a live summary path.

```bash
uv sync --locked --group dev
uv run python -m scripts.reset_db
uv run python run.py
```

Confirm the exact loopback app before opening it:

```bash
curl -s http://127.0.0.1:8765/api/health
```

Expected identity:

```json
{"status":"ok","application":"juniper-vale-loss-desk","environment":"synthetic-local","data":"synthetic"}
```

Then visit `http://127.0.0.1:8765/welcome` and choose a committed synthetic role.

## First business journey

1. Choose **Maya Chen**, the policy service representative.
2. Open policy `JVM-HO-20481` and inspect the overnight-mirror timestamp and coverage.
3. Record a new first notice. The service copies a frozen coverage snapshot into the claim.
4. Append a synthetic evidence record.
5. Switch to **Priya Nair**, the evidence reviewer, and verify received evidence.
6. Switch to **Eli Brooks**, the adjuster, and move the claim through its allowed states. Two verified records are required before decision review.
7. Record an approval with a settlement amount (checked against the frozen snapshot and queued to the payments outbox) or a denial with a rationale.
8. Switch to **Theo Martin**, the technical lead, and inspect System Evidence (mirror, bridge, outbox, backfill posture) and the Change Desk.

Every mutation is authorized on the server, recorded in `claim_events`, and appended to `audit_log`.

## Second journey: the inherited operations

Open `JVM-CL-250871` and `JVM-CL-250902` to see pre-migration claims: generation-1 coverage snapshots, an unmigrated limit, the `AS400-000000` sentinel case reference, and evidence awaiting the paused checksum backfill. Then reproduce the three operational pressures:

```bash
uv run python -m scripts.pressure surge                                      # duplicate + drifting bridge intake
uv run python -m scripts.mirror_import fixtures/polaris/extract_0043.psv     # cancellation + quarantined row
uv run python -m scripts.dispatch_outbox --crash-after 1                     # interrupted payment dispatch
uv run python -m scripts.dispatch_outbox                                     # resume; note the duplicate ledger line
```

Each pressure, its trigger/masking/symptom breakdown, and where its evidence lands are documented in [docs/operations.md](docs/operations.md).

## Policy documents

A sample of declarations pages and policy wording, as plain-text Markdown, is in [fixtures/policy_documents](fixtures/policy_documents/README.md). The app does not read them yet.

## Inspect state

The local SQLite file is `.local/loss-desk.db` and is ignored by Git.

```bash
sqlite3 .local/loss-desk.db '.tables'
sqlite3 -header -column .local/loss-desk.db 'select claim_number,status,legacy_case_ref from claims;'
```

Reset it at any time with `uv run python -m scripts.reset_db`.

## Tests and checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
uv run python -m scripts.check_docs
```

The tests exercise business behavior, direct authorization failures, CSRF, escaped evidence output, deterministic fixtures, retrieval limits, local security headers, links, handoff schemas, and documentation freshness. Composed-page Hallmark validation is documented in [docs/validation/hallmark.md](docs/validation/hallmark.md); the fresh-context responsive, keyboard, permission, reduced-motion, no-JavaScript, and native-zoom run is recorded in [docs/validation/browser-matrix.md](docs/validation/browser-matrix.md).

## What is implemented and what is not

| Kind | Included |
| --- | --- |
| Implemented baseline | policy/claim/evidence journey, role authorization, CSRF, audit log, deterministic mixed-generation seed, same-origin UI/API, sequenced Polaris mirror import, pinned FNOL v1 bridge with dedupe/drift conflicts, transactional payment outbox with at-least-once dispatcher |
| Deterministic simulation | extractive summary fallback, keyword evidence retrieval, delayed stakeholder messages, recorded surge replay, extract fixtures, file-ledger dispatch |
| Inherited legacy | generation-1 coverage snapshots and the unmigrated-limit sentinel, paused evidence-checksum backfill, AS400 case references, the v1 wire dialect |
| Learner task | provider gateway, Chroma RAG and evaluation, one bounded agent, durable orchestration, Neo4j/GraphRAG |
| Optional future integration | AWS, GCP, or Both mappings in `docs/cloud-paths.md`; no active cloud resources |

SQLite is not PostgreSQL. The keyword retriever is not Chroma. The relationship export is not Neo4j. The outbox ledger file is not Kafka. The mirror import reads committed fixtures, not a live feed. The role picker is not production authentication. See `docs/architecture.md`.

## First-days map

Start with the [Understand Anything onboarding guide](docs/UA_ONBOARDING.md), then use:

- [Architecture and limits](docs/architecture.md)
- [Operations runbook](docs/operations.md)
- [Roles and security](docs/roles-and-security.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Repository map](docs/repository-map.md)
- [Architecture views](docs/visualizations/README.md)
- [Engineering evidence handoff](docs/handoff.md)

The committed `.ua/knowledge-graph.json` and Archify HTML are generated learning artifacts. Learners can read their Markdown and static HTML entrypoints without installing either authoring tool.

## Safety and provenance

No private curriculum PDF, learner submission, real-client code, sanitizer material, production URL, credential, model response, or customer record is committed. The browser-boundary correction record is documented under `docs/validation/`.
