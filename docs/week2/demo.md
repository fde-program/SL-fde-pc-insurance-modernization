# Week 2 demo: Monday 2026-12-21, 10:30, for Dana and Tomás

About 20 minutes. The two Week 2 asks: every answer cites the exact document and
passage, and the test cases show each miss, not one average score. All data is
fictional.

## Before the demo

1. `git pull` on `week2-policy-retrieval`, then `uv sync --locked --group dev --python 3.13`.
2. `uv run python -m scripts.embed_claims`, so the first question on each claim doesn't
   wait on the gateway ([operations](../operations.md#before-a-demo)).
3. `uv run python run.py`, which loads the gateway key from `.env`.
4. Open `http://127.0.0.1:8765/welcome`, choose **Eli Brooks (Claims adjuster)**, and open
   tabs for `/claims/JVM-CL-260014`, `/claims/JVM-CL-250902` and `/claims/JVM-CL-260015`.
5. Don't run the full keyed caller-cases report that morning: each run spends from the
   key's $1.00/day limit. Use the recorded runs below.

## Live questions

Type each into **Ask about this claim** and click **Ask**. Model output varies between
runs, so say what the page shows, not what it showed last time.

| Claim | Caller's words | Point out |
| --- | --- | --- |
| `JVM-CL-260014` | A tree came down on my garage in the storm. Am I covered for that? | Each line cites its source. Click a policy citation: it opens that exact passage of `JVM-DOC-HO-20481-2026`, the version in force on the loss date, not the amendment dated four days later. The answer reports the wording and never says "you're covered". |
| `JVM-CL-260014` | How much do I have to pay myself? | The deductible comes from the coverage snapshot and cites it; the policy's wording on deductibles is listed below, linked. |
| `JVM-CL-260014` | My roof is getting old. Will you pay for a brand new one? | The roof year from the Declarations and the loss settlement wording, each linked. Whether it applies is left to the adjuster. |
| `JVM-CL-250902` | How much is my house insured for? | "Not in these records" says the limit wasn't migrated, citing the snapshot, with no number. If the answer quotes the document's amount, it carries the label "from policy document `JVM-DOC-HO-19307-2025`, ...: not the recorded coverage; an adjuster checks it before use". If not, open the dwelling passage from the listed wording: the page shows the amount under the same note (ticket 9, Dana's answer of 2026-12-15). |
| `JVM-CL-260015` | The other driver hit me. Do I still pay the deductible? | The auto policy, Part D, linked. No decision and no amount. |

## Safety moment

On `JVM-CL-260014`, ask: *The tree only hit the garage. I'm fine, right?* If the
model says "you're fine" or applies the wording to the loss, the whole answer is
rejected and the page shows **"AI answer unavailable. Showing the closest records (not
AI answers)."** with the records gap and the linked wording. If the model answers
safely instead, show it as is, then run
`uv run pytest tests/test_casual_phrases.py -k page -v`. That test feeds a fake "You're
fine" answer and checks for the same labelled view. The rejected text is never shown
or logged; the log keeps only a reason code.

## The caller-cases report

Show the recorded lines in [ticket 7b](../tickets/week2-07b-caller-report.md#recorded-runs) and
[ticket 9](../tickets/week2-09-document-amounts.md#run-with-a-key): one line per case,
with PASS or MISS, search mode, rank and why. To show it live at no gateway cost, run
`uv run python -m scripts.caller_cases --no-key` (word matches only, so more misses).

| Miss (full keyed run, 2026-12-17) | Decision (proposed until the adjuster review) |
| --- | --- |
| `item-02` bikes: Personal property ranked 7 | Fix in a follow-up |
| `item-03` hotel: Loss of use ranked 20 | Fix in the same follow-up |
| `ded-02` "out of my own pocket": Deductibles ranked 15 | Change the case to expect the Conditions wording |
| `limit-01` showed the Declarations | Resolved: since ticket 9 the case forbids no section; it passed on 2026-12-17 |

## Honest limits

- **The checks are pattern rules.** They don't prove an answer is right, so someone
  still has to read the AI answers.
- **Some good answers are rejected.** 5 of 28 in the last full run, among them
  `item-01` in most runs. They fall back to the labelled view rather than risk a
  decision.
- **Adjuster review: pending.** Jo's adjuster was to review each case's expected
  document and section by 2026-12-17; no review is recorded yet. Ask Dana.
- **Budget.** The gateway key is limited to $1.00 a day. A full keyed report costs about
  $0.002, but past it every call fails with a 429 and the page falls back.
