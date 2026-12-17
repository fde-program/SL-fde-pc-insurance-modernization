# 9. Quote a document's amount on an unmigrated claim, labelled

Part of the [Week 2 spec](../week2/spec.md). Decision:
[ADR 0006](../adr/0006-document-amounts-on-unmigrated-claims.md), from Dana's answer to
open question 1 (email, 2026-12-15, 6:30 PM, settled with Tomás). Supersedes the
document-figure part of [ticket 5](week2-05-unmigrated-coverage.md).

**Story.** As an adjuster on an old claim whose limit wasn't migrated, I want to see the
amount the policy document on file prints, clearly marked as the document's and linked to
it, so I can check it against the archived form instead of hunting for it. I don't want
it passed off as the recorded coverage or a decision.

**Ticket.** When the claim's coverage, read through `app/legacy/coverage.py`, is
unmigrated (today only `JVM-CL-250902`):

- the coverage section keeps saying the figure is not migrated, with no number;
- the claim's policy document is searched, shown and given to the model as printed;
- an answer line may quote an amount only exactly as the one passage it cites prints it,
  in a line that reports the document ("The policy document lists a dwelling limit of
  ..."). The app labels it "from policy document <ID>, <passage>: not the recorded
  coverage; an adjuster checks it before use" and links the passage;
- still rejected, with the labelled fallback shown: any figure the cited passage doesn't
  print exactly as quoted, any figure cited to `[COVERAGE]` on that claim, a line citing
  more than that one passage, and any line applying the amount to the loss, calling it
  the recorded coverage, or saying the loss is covered;
- the wording listed under an answer, and the document page, say that any amount in
  them is the document's, not the recorded coverage, for an adjuster to check.

Claims with migrated coverage are unchanged.

**Done when**

- On `JVM-CL-250902`, a fake model's "The policy document lists a dwelling limit of
  $365,000" citing the dwelling passage is shown with the label and passage link, and
  the page still says the records don't hold the limit, with no number.
- The same amount cited to `[COVERAGE]`, a different or reworded figure, a figure cited
  to another passage, and "so this loss is covered" are each rejected, and nothing the
  app says holds a figure (`tests/test_document_amounts.py`).
- On `JVM-CL-260016` and `JVM-CL-260014`, a figure from the document is still rejected.
- The caller-cases report fails the run on any figure outside the two labels, and the
  `JVM-CL-250902` cases pass in both modes.

## Run with a key

Not yet run. To save the gateway budget, run only the changed cases:
`uv run --env-file .env python -m scripts.caller_cases --only limit-01 limit-02`.
