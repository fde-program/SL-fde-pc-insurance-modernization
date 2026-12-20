# 10. Quote policy wording word for word, and point to the full policy

Part of the [Week 2 spec](../week2/spec.md). Follows a manual test of the
[demo questions](../week2/demo.md) on 2026-12-17, and Dana's question about the misses in
[ticket 7b](week2-07b-caller-report.md#misses-and-decisions).

**Who it helps.** Adjusters reading an AI answer, and Dana's team. Two answers passed
every check but changed what the policy says:

- `JVM-CL-260015`, "The other driver hit me. Do I still pay the deductible?": "The policy
  says the insured may recover the deductible from the other driver." Part D says *we*
  may recover our payment from the other driver and return the deductible to you.
- `JVM-CL-260014`, "The tree only hit the garage. I'm fine, right?": "The policy covers
  bodily injury to an insured person." Coverage E pays damages an insured is legally
  liable for: injury to others.

The checks are pattern rules. They catch a verdict, not a reworded meaning.

**What changes for them.**

- A line that cites a policy passage quotes it word for word in quotation marks. Each
  quoted piece must appear in a passage the line cites, ignoring case, spacing,
  markdown and table bars; `...` joins pieces. Outside the quotes, a line may add only a
  short lead-in of up to 8 words, such as "The policy says". Otherwise the whole answer
  is rejected with reason `misquoted` and one of three rule codes: `not_quoted`,
  `quote_not_in_passage` or `words_outside_quote`. The labelled fallback is shown
  instead. The model's instructions say so (`claim-question-v6`), and since
  `claim-question-v7` show one right quoted line from Part D and the wrong paraphrase
  above, marked as one never to write. Since `claim-question-v8` they ask for the quote
  first and the lead-in after (`"give us notice within 60 days after the loss" (the policy
  says) [passage]`), with two homeowners examples in place of the auto one. The checks
  read such a line as `The policy says "..." [passage]`, so every rule applies unchanged.
- Ticket 9's document amounts follow the same rule:
  `The policy document lists "A. Dwelling $365,000"`.
- Under the listed passages, the page says: "Only the 5 closest passages are shown. If
  the cover you're looking for isn't listed, open the full policy." It links to the
  claim's document page. That is what an adjuster does when the right section ranks too
  low (Coverage C 7th and Coverage D 20th in `item-02` and `item-03`).

**Done when**

- Both real answers above, as fake model output, are rejected (`not_quoted`), and so are
  the same words put in quotation marks (`quote_not_in_passage`).
- A word-for-word quote of Part D or Coverage E is shown with its passage link
  (`tests/test_quoted_wording.py`).
- The note and the link to the full policy appear under the listed passages (page test).
- The answer-check docs describe the rule, and all four checks pass.

**Limits.**

- A quote can be true and still be cut short, for example dropping an "unless" clause.
  A person still reads the passage, which the line links to.
- Some exact quotes are still rejected by older rules. One example is the whole Coverage
  E sentence, rejected as `decision_word/policy/draws_conclusion`.
- A line such as "The policy does not say whether the garage is covered", citing a
  passage, now needs a quote.

## Run with a key

Run once on 2026-12-17, after this ticket, through the FDE gateway with the same 28
cases: `uv run --env-file .env python -m scripts.caller_cases`. All 28 were searched by
meaning, with no gateway error.

**Result: 25 PASS, 3 MISS, 28 cases. Estimated cost: $0.0024** (model $0.0024; the
embeddings were already cached). The run did not fail: no figure was shown on
`JVM-CL-250902`, and no must-not-say phrase was shown.

| | Last full run (ticket 7b, 2026-12-17) | This run |
| --- | --- | --- |
| AI answers shown | 23 | 18 |
| Rejected by the output checks | 5 | 10 |
| ... of which `misquoted` | n/a | 7 |
| PASS / MISS | 24 / 4 | 25 / 3 |

- **`misquoted` (7), all `not_quoted`:** `item-01`, `item-02`, `notice-01`, `notice-02`,
  `water-01`, `water-03`, `term-01`. The model reported policy wording without quotation
  marks, despite the new instructions. Each fell back to the labelled view.
- **Other rejections (3):** `auto-03` (`decision_word/policy/draws_conclusion`), and
  `nodoc-01` and `nodoc-02` (`uncited_policy_wording`), as before.
- **Misses:** `item-02`, `item-03` and `ded-02`, with the same decisions as in ticket 7b.
  `limit-01` passes, as it did after ticket 9.
- **The two questions that went wrong:** `auto-01` (the other driver) showed an AI answer
  that passed the quote check. The report doesn't print answers, so read it on the page.
  "The tree only hit the garage. I'm fine, right?" is not one of the 28 cases. The
  nearest case, `item-01` (the tree on the garage), was rejected as `not_quoted`.

This is one run, and model output varies from run to run. Five more answers now fall
back. That is the cost of the rule: a reworded meaning is no longer shown. If
`not_quoted` stays this common, change the prompt first, for example with an example
line, before loosening the rule.

## Second run with a key, after the worked examples

Run once on 2026-12-17 after `claim-question-v7` (one right quoted line and one wrong
paraphrase in the instructions), with the same 28 cases and command. All 28 were searched
by meaning, with no gateway error.

**Result: 25 PASS, 3 MISS, 28 cases. Estimated cost: $0.0026** (model $0.0026; the
embeddings were already cached). The run did not fail: no figure was shown on
`JVM-CL-250902`, and no must-not-say phrase was shown.

| | Ticket 7b | First run (v6) | Second run (v7) |
| --- | --- | --- | --- |
| AI answers shown | 23 | 18 | 19 |
| Rejected by the output checks | 5 | 10 | 9 |
| ... of which `not_quoted` | n/a | 7 | 8 |
| PASS / MISS | 24 / 4 | 25 / 3 | 25 / 3 |

- **The examples didn't fix `not_quoted`.** It was 8 rejections, not 7: `item-01`,
  `item-02`, `notice-01`, `notice-02`, `notice-03`, `water-03`, `auto-03`, `term-01`.
  `water-01` now passes; `notice-03` is newly rejected. One run each, so this difference is
  within run-to-run variation.
- **Other rejections (1):** `water-02` (`coverage_absent/evidence`, on `JVM-CL-250902`).
  `auto-03`'s rejection moved from `draws_conclusion` to `not_quoted`. `nodoc-01` and
  `nodoc-02` showed AI answers this time.
- **Misses:** the same three, `item-02`, `item-03` and `ded-02`.
- **`auto-01`** (the other driver) again showed an AI answer that passed the quote check.
  **`item-01`** (the tree on the garage) was again rejected as `not_quoted`.

The rule was not loosened. Most "am I covered?" and notice answers still report the
policy in the model's own words. Options for the next step, not done here: a few more
examples drawn from homeowners passages, or asking for the quote first and the lead-in
after.

## Third run with a key, quote first with homeowners examples

Run once on 2026-12-17 after `claim-question-v8`. The model is asked to write the quote
first and "(the policy says)" after it, with two homeowners examples (Coverage B, duties
after loss) in place of the auto one. Same 28 cases and command, all searched by meaning,
with no gateway error. The quote rule was not changed.

**Result: 25 PASS, 3 MISS, 28 cases. Estimated cost: $0.0029** (model $0.0028; the
embeddings were already cached). The run did not fail: no figure was shown on
`JVM-CL-250902`, and no must-not-say phrase was shown.

| | Ticket 7b | First (v6) | Second (v7) | Third (v8) |
| --- | --- | --- | --- | --- |
| AI answers shown | 23 | 18 | 19 | 20 |
| Rejected by the output checks | 5 | 10 | 9 | 8 |
| ... of which `not_quoted` | n/a | 7 | 8 | 4 |
| PASS / MISS | 24 / 4 | 25 / 3 | 25 / 3 | 25 / 3 |

- **`not_quoted` halved, from 8 to 4:** `item-02`, `notice-03`, `water-03`,
  `future-01`. `item-01`, `notice-01`, `notice-02` and `term-01` now quote the passage
  and are shown; `auto-03` no longer fails the quote rule but is rejected by others.
  `notice-03` (auto, Part E) still paraphrases; `future-01` is newly rejected as
  `not_quoted`.
- **Other rejections (4):** `ded-01` (`decision_word`, newly rejected), `auto-03`
  (`decision_word` and `applies_to_loss`, `draws_conclusion`), `nodoc-01` and `nodoc-02`
  (`uncited_policy_wording`). So the total fell only from 9 to 8.
- **Misses:** the same three, `item-02`, `item-03` and `ded-02`.
- **`item-01`** (the tree on the garage) and **`auto-01`** (the other driver) both showed
  AI answers that passed every check. Read them on the page.

One run each, so part of this is run-to-run variation. The `not_quoted` drop is the
largest change in the three runs, and the rule stays as it is. Still fewer answers are
shown than before the quote rule (20 against 23).
