# 9. Quote a document's amount on an unmigrated claim, labelled

Part of the [Week 2 spec](../week2/spec.md). Decision:
[ADR 0006](../adr/0006-document-amounts-on-unmigrated-claims.md), from Dana's answer to
open question 1 (email, 2026-12-15, 6:30 PM, settled with Tomás). Supersedes the
document-figure part of [ticket 5](week2-05-unmigrated-coverage.md).
Since [ticket 10](week2-10-quoted-wording.md), the line also quotes the passage's words
word for word: `The policy document lists "A. Dwelling $365,000"`.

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

Run on 2026-12-17 through the FDE gateway, on the 12 cases changed by this ticket and by
the casual-phrase check, to save the gateway budget:
`uv run --env-file .env python -m scripts.caller_cases --only limit-01 limit-02 item-01
item-02 item-04 water-01 water-02 water-03 auto-02 auto-03 nodoc-01 nodoc-02`.

**Result: 11 PASS, 1 MISS, 12 cases.** All 12 were searched by meaning. 9 AI answers
were shown and 3 were rejected by the output checks. The estimated cost was $0.0010.

- **`JVM-CL-250902` figures outside the labels: none shown.** The run did not fail.
- **`limit-01`:** the answer was rejected as `document_amount_not_reported`: a line held
  a figure from the dwelling passage without reporting it as the document's ("The policy
  document lists ..."). The page showed the fallback, which says the records don't hold
  the limit.
- **`limit-02`:** an AI answer was shown and passed the checks. The report doesn't
  print answers, so it doesn't say whether that answer quoted the deductible under the
  label; the fake-model tests in `tests/test_document_amounts.py` cover the label and
  passage link.
- **`nodoc-01`, `nodoc-02`:** rejected as `uncited_policy_wording`, as in [ticket 7b](week2-07b-caller-report.md#rejections).
- **The one miss** is `item-02` (Personal property ranked 7), the same miss and decision
  as in [ticket 7b](week2-07b-caller-report.md#misses-and-decisions).
- **Casual and decision phrases: none shown** in the ten "am I covered?" cases.

A person still has to read the AI answers: the checks are pattern rules and don't say an
answer is right.
