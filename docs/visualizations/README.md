# Architecture visualizations

These standalone local HTML views are generated from committed repository evidence at source revision `9e06b3598166a0ebafc910d737bbf0571c339d34`. Learners can open them directly; they load no application data and require neither a running server nor Archify.

- [Inherited system architecture](loss-desk-architecture.html) — the human claim path, signed FNOL v1 adapter, sequenced Polaris mirror, transactional outbox, at-least-once dispatcher, SQLite ownership, and deliberately unsolved modernization seams
- [Claim and payment-instruction journey](claim-journey.html) — policy confirmation through frozen coverage, evidence review, human decision, audit evidence, and approval-only outbox enqueue
- [Complete SQLite data model](loss-desk-erd.html) — all eleven physical tables and columns, including idempotency, mirror/quarantine, payment delivery, and paused-backfill evidence
- [Claim authority lifecycle](claim-authority-lifecycle.html) — guarded states, recoverable evidence work, terminal human decisions, and approval side effects

## Coverage and reading order

Start with the architecture overview, follow the claim journey, inspect the ERD when a persistent consequence is unclear, then use the lifecycle view for state authority. Implemented components are sourced to committed code. Cards describing learner evolution are explicitly open work, not shipped services.

The architecture candidate retains an automated route-readability advisory at two shared-node crossings; all required showcase gates passed, but no human pixel-by-pixel perceptual review is claimed. The dense ERD retains two advisory multi-bend actor relationships. Workflow and lifecycle checks passed without diagnostics.

## Provenance and regeneration

The committed candidates live under `.archify/`. They pin the local-only repository identity, forty-character source revision, source paths, and line ranges. Archify `3.2.0` was already installed; it passed `doctor` and was not upgraded. Finalization used a task-owned Chrome wrapper that applied the same deny-first loopback-only sandbox, closed non-loopback proxy, and resolver denial as the application browser matrix before Archify opened each static artifact.

With an already available Archify installation, regenerate from the repository root (substitute its actual `bin/archify.mjs` path):

```bash
node /path/to/archify/bin/archify.mjs finalize architecture \
  .archify/architecture-loss-desk-20261029-225428/candidate.json \
  docs/visualizations/loss-desk-architecture.html \
  --repo-root "$PWD" --quality showcase --out-dir .archify/review-architecture --json

node /path/to/archify/bin/archify.mjs finalize workflow \
  .archify/workflow-claim-journey-20261029-225428/candidate.json \
  docs/visualizations/claim-journey.html \
  --repo-root "$PWD" --quality showcase --out-dir .archify/review-workflow --json

node /path/to/archify/bin/archify.mjs finalize erd \
  .archify/erd-loss-desk-20261029-225428/candidate.json \
  docs/visualizations/loss-desk-erd.html \
  --repo-root "$PWD" --quality standard --out-dir .archify/review-erd --json

node /path/to/archify/bin/archify.mjs finalize lifecycle \
  .archify/lifecycle-claim-authority-20261029-225428/candidate.json \
  docs/visualizations/claim-authority-lifecycle.html \
  --repo-root "$PWD" --quality showcase --out-dir .archify/review-lifecycle --json
```

The authoring tool is not a learner runtime dependency. If architecture-relevant source changes, update citations and meaning in the candidate, rerun the complete finalize command, refresh `.ua/knowledge-graph.json` and `docs/UA_ONBOARDING.md`, then run `uv run python -m scripts.check_docs`.
