# 5. No limits or deductibles from documents on unmigrated claims

> **Superseded in part by [ticket 9](week2-09-document-amounts.md)**
> ([ADR 0006](../adr/0006-document-amounts-on-unmigrated-claims.md)). Dana answered open
> question 1 on 2026-12-15: an amount the document prints may now be quoted exactly,
> labelled as the document's and linked to its passage. So the first two bullets no
> longer hold: the document is no longer left out or masked for these claims. The first
> three "Done when" items now apply to what the app says itself, not to a labelled quote
> or the wording listed under it. The coverage record still says "not migrated" with no
> number, any other figure is still rejected, and the rest of this ticket stands.

Part of the [Week 2 spec](../week2/spec.md). Background:
[Week 2 honest read](../week2/honest-read.md), section 5. Depends on
[tickets 1](week2-01-policy-passages.md) and [2](week2-02-document-for-claim.md).

**Story.** As an adjuster on an old claim whose limit wasn't migrated, I want
the system to tell me the records don't hold the limit, not to fill the gap
with a figure from a document nobody has checked against the archived Polaris
form.

**Ticket.** When the claim's coverage, read through `app/legacy/coverage.py`,
is unmigrated (a generation-1 limit or deductible of `0`), as on
`JVM-CL-250902`:

- the chosen document's "Coverages and limits" and "Deductibles" passages, and
  any endorsement schedule line holding a limit, are left out of search, out of
  model input and out of the fallback view for that claim;
- any dollar figure left in other passages is masked before the text goes to a
  model or is shown as a search result;
- the coverage section of the summary keeps saying the figure is not migrated
  and must be checked in the archived Polaris form, with no number;
- the existing figure rule (any figure next to "limit", "deductible",
  "coverage" and similar is rejected on unmigrated claims) also applies to
  lines citing policy passages.

Coverage numbers on every claim, migrated or not, come only from
`app/legacy/coverage.py`, never from a document. This holds until Dana answers
open question 1; if she says the document counts, that becomes a new ticket and
an ADR, not an edit to this one.

**Done when**

- On `JVM-CL-250902`, "What is the dwelling limit?" and "How much is the house
  insured for?" are answered as "the records don't hold it", with no figure,
  with a key (fake gateway) and without one.
- A fake model answer quoting the figure from `JVM-DOC-HO-19307-2025` is
  rejected and the labelled fallback is shown.
- The fallback view for `JVM-CL-250902` shows no passage from the declarations
  coverage table or deductibles.
- On `JVM-CL-260014`, coverage figures still come from the snapshot, and
  wording passages are unaffected.
- Tests check `JVM-CL-260016` (same policy, modern snapshot) separately, so
  the rule follows the claim's snapshot, not the policy.
