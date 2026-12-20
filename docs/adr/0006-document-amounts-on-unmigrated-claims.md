# ADR 0006: Quote a document's amount on an unmigrated claim, labelled, never as coverage

Status: accepted

## Context

`JVM-CL-250902`'s coverage record stores its dwelling limit and deductible as
generation-1 `0`: "not migrated, check the archived Polaris form". Its policy document,
`JVM-DOC-HO-19307-2025`, prints both. Until now the rule was never to quote a dwelling
limit for that claim ([ticket 5](../tickets/week2-05-unmigrated-coverage.md)), and the
[data findings note](../week2/data-findings.md) asked Dana (question 1) whether the
document counts as the archived form. Ticket 5 said an answer that changes the rule needs
a new ticket and an ADR, not an edit to ticket 5.

Dana answered by email on 2026-12-15 at 6:30 PM, having settled it with Tomás.

## Decision

On a claim whose coverage was not migrated (today only `JVM-CL-250902`):

- The coverage record keeps saying the limit or deductible wasn't migrated, with no
  number. Nothing fills it in, and coverage still comes only from
  `app/legacy/coverage.py`.
- Where the policy document on file prints an amount, an answer may quote it exactly as
  printed, labelled as coming from that document with a link to the passage: "from
  policy document <ID>, <passage>: not the recorded coverage; an adjuster checks it
  before use". The app adds the label, not the model.
- It is never presented as the recorded coverage or as a coverage decision. A line that
  cites the coverage snapshot for it, quotes a figure the cited passage doesn't print, or
  applies it to the loss is rejected, as is the whole answer.
- An adjuster checks the amount before it is used on the claim or sent outside the
  company.

Claims whose coverage was migrated are unchanged: figures come only from the snapshot,
and the model gets their policy passages with amounts masked.

This follows [ADR 0002](0002-human-authority.md): the model may report what a document
says, but people decide claims. A quoted amount is information for the adjuster, not a
limit of coverage or an amount to pay.

## Consequences

The search, the document page and the wording listed under an answer show the unmigrated
claim's document as printed, with a note that its amounts are the document's and not
the recorded coverage. The model is given those passages as printed, so the output checks,
not masking, now keep figures out of what the app says. The claim summary does not use
policy passages, so its rule is unchanged: no document figure on an unmigrated claim.
Implemented by [ticket 9](../tickets/week2-09-document-amounts.md).
