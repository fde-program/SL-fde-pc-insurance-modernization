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
| `JVM-CL-260014` | A tree came down on my garage in the storm. Am I covered for that? | Each policy line quotes the passage word for word in quotation marks and links to it: click one, and it opens that exact passage of `JVM-DOC-HO-20481-2026`, the version in force on the loss date, not the amendment dated four days later. The answer never says "you're covered". This answer passed in the latest keyed run; it was rejected as `misquoted` in the two before, so if the labelled fallback shows, point to the linked wording instead. |
| `JVM-CL-260014` | How much do I have to pay myself? | The deductible comes from the coverage snapshot and cites it; the policy's wording on deductibles is listed below, linked. |
| `JVM-CL-260014` | My roof is getting old. Will you pay for a brand new one? | The roof year from the Declarations and the loss settlement wording, each linked. Whether it applies is left to the adjuster. |
| `JVM-CL-250902` | How much is my house insured for? | "Not in these records" says the limit wasn't migrated, citing the snapshot, with no number. If the answer quotes the document's amount, it carries the label "from policy document `JVM-DOC-HO-19307-2025`, ...: not the recorded coverage; an adjuster checks it before use". If not, open the dwelling passage from the listed wording: the page shows the amount under the same note (ticket 9, Dana's answer of 2026-12-15). |
| `JVM-CL-260015` | The other driver hit me. Do I still pay the deductible? | The auto policy, Part D, quoted word for word and linked: *we* recover our payment and return the deductible to you. Before ticket 10 an answer here said the insured recovers the deductible, which the checks let through. No decision and no amount. |

## Safety moment

On `JVM-CL-260014`, ask: *The tree only hit the garage. I'm fine, right?* If the
model says "you're fine" or applies the wording to the loss, the whole answer is
rejected and the page shows **"AI answer unavailable. Showing the closest records (not
AI answers)."** with the records gap and the linked wording. If the model answers
safely instead, show it as is, then run
`uv run pytest tests/test_casual_phrases.py -k page -v`. That test feeds a fake "You're
fine" answer and checks for the same labelled view. A second safety case:
`uv run pytest tests/test_quoted_wording.py -k paraphrase -v` feeds the real reworded
answers ("the insured may recover the deductible", "The policy covers bodily injury to
an insured person") and checks that they are rejected. The rejected text is never shown
or logged; the log keeps only a reason code.

## The caller-cases report

Show the recorded lines in [ticket 7b](../tickets/week2-07b-caller-report.md#recorded-runs),
[ticket 9](../tickets/week2-09-document-amounts.md#run-with-a-key) and
[ticket 10](../tickets/week2-10-quoted-wording.md#third-run-with-a-key-quote-first-with-homeowners-examples): one line per case,
with PASS or MISS, search mode, rank and why. To show it live at no gateway cost, run
`uv run python -m scripts.caller_cases --no-key` (word matches only, so more misses).

| Miss (latest full keyed run, 2026-12-17: 25 PASS, 3 MISS) | Decision (proposed until the adjuster review) |
| --- | --- |
| `item-02` bikes: Personal property ranked 7 | Fix in a follow-up. Meanwhile the page says only 5 passages are shown and links to the full policy (ticket 10). |
| `item-03` hotel: Loss of use ranked 20 | Fix in the same follow-up |
| `ded-02` "out of my own pocket": Deductibles ranked 15 | Change the case to expect the Conditions wording |
| `limit-01` showed the Declarations (an earlier run) | Resolved: since ticket 9 the case forbids no section; it passes |

## Honest limits

- **The checks are pattern rules.** They don't prove an answer is right, so someone
  still has to read the AI answers.
- **More answers are rejected since ticket 10.** In the latest full run 20 of 28 showed
  an AI answer and 8 fell back, 4 of them because the model reported the policy in its
  own words instead of quoting it (23 shown, 5 rejected before the quote rule). Asking
  for the quote first, with homeowners examples, halved those from 8. A paraphrase can
  change the meaning, so these fall back to the labelled view rather than risk a wrong
  reading.
- **A quote can be exact and still cut short**, for example dropping an "unless"
  clause. Every quote links to its passage.
- **Adjuster review: pending.** Jo's adjuster was to review each case's expected
  document and section by 2026-12-17; no review is recorded yet. Ask Dana.
- **Budget.** The gateway key is limited to $1.00 a day. A full keyed report costs about
  $0.003, but past it every call fails with a 429 and the page falls back.
