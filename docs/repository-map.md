# Repository map

```text
.
├── app/
│   ├── legacy/          # Inherited surfaces: snapshot generations, Polaris import, FNOL v1
│   ├── modernization/   # Extension contracts and local baselines
│   ├── routes/          # HTML, read-only JSON, and the pinned /api/v1 bridge adapter
│   ├── services/        # Transactional claim/evidence workflows and the payment outbox
│   ├── static/          # Local design tokens, application CSS, progressive JS
│   ├── templates/       # Role-aware Jinja workbench
│   ├── auth.py          # Actor, CSRF, and permission enforcement
│   ├── db.py            # SQLite schema and transaction helper
│   ├── domain.py        # Roles, permissions, statuses, transition rules
│   ├── main.py          # FastAPI application factory
│   ├── repositories.py  # Joined reads, operations posture, transactional write facade
│   └── seed.py          # Deterministic mixed-generation seed
├── docs/                # Architecture, security, operations, handoff, ADRs
├── fixtures/            # Recorded Polaris extracts and FNOL v1 surge traffic
├── handoff/             # Producer evidence contract plus payments-compatible projection
├── scripts/             # Reset, pressure, mirror import, outbox dispatch, docs checks
├── tests/               # Journey, security, fixture, page, seam, legacy-contract, handoff tests
├── training/evaluation/ # Retrieval evaluation cases (caller_cases.json has a report)
├── pyproject.toml       # Runtime and validation dependencies
└── run.py               # Loopback development entry point
```

## Dependency direction

```text
run.py
  -> app.main
     -> routes
        -> auth + domain
        -> claim/evidence services
           -> repositories
              -> SQLite transaction helper
```

Templates and static assets depend on route-provided view models. They do not call the database or own authorization. Modernization adapters depend on contracts and read repositories but cannot record claim decisions.

## Start points by task

| Task | Start here | Follow next |
|---|---|---|
| Run the product | `README.md` | `run.py`, `app/main.py` |
| Change a workflow rule | `app/domain.py` | relevant service and journey test |
| Change a page | relevant route | template, CSS, page/security tests |
| Extend a modernization seam | `app/modernization/contracts.py` | `app/modernization/local_baseline.py`, `docs/architecture.md` limits |
| Change the claim summary | `app/modernization/claim_summary.py` | `app/modernization/bedrock.py`, `tests/test_claim_summary.py`, `tests/test_summary_output_checks.py`, `tests/test_casual_phrases.py`, `tests/test_bedrock_gateway.py` |
| Change "Ask about this claim" | `app/modernization/claim_question.py` | `app/routes/web.py` (`ask_about_claim`), `app/templates/claim_detail.html`, `tests/test_claim_question.py`, `tests/test_unmigrated_coverage.py`, `tests/test_document_amounts.py` |
| Change how answers may use policy wording | `app/modernization/policy_wording.py` | `app/modernization/claim_question.py`, `app/routes/web.py` (`claim_policy_document`), `app/templates/claim_document.html`, `tests/test_passage_citations.py`, `tests/test_answer_check_rules.py`, `tests/test_quoted_wording.py` |
| Change how policy documents are split or redacted | `app/modernization/policy_documents.py` | `scripts/policy_passages.py`, `tests/test_policy_documents.py` |
| Change how a claim's records are searched | `app/modernization/claim_search.py` | `app/modernization/bedrock.py` (`TitanEmbedder`), `scripts/embed_claims.py`, `tests/test_claim_search.py`, `tests/test_no_cross_policy.py`, `tests/test_unmigrated_coverage.py` |
| Add or change a caller-worded case | `training/evaluation/caller_cases.json` | `scripts/caller_cases.py`, `tests/test_caller_cases.py`, `docs/tickets/week2-07a-caller-cases.md`, `docs/tickets/week2-07b-caller-report.md` |
| Change which policy document a claim gets | `app/modernization/claim_document.py` | `app/routes/web.py` (`render_claim_page`), `app/templates/claim_detail.html`, `tests/test_claim_document.py` |
| Reproduce an operational pressure | `docs/operations.md` | `scripts/pressure.py`, `scripts/mirror_import.py`, `scripts/dispatch_outbox.py` |
| Touch a legacy contract | `docs/adr/0004-fnol-v1-compatibility.md` | `app/legacy/`, `tests/test_fnol_v1.py`, `tests/test_mirror_import.py` |
| Inspect security | `docs/roles-and-security.md` | `app/auth.py`, route mutation, security tests |
| Validate the team handoff | `docs/handoff.md` | producer manifest, payments projection, handoff tests |
| Reset local data | `scripts/reset_db.py` | `app/seed.py` |
