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
  instead. The model's instructions say so (`claim-question-v6`).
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
