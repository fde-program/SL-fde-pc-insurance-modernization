# 8. A short data findings note for Dana

Part of the [Week 2 spec](../week2/spec.md). Source:
[Week 2 honest read](../week2/honest-read.md).

**Story.** As Dana, I want one short page on what's wrong with the policy
documents and what you need from me, without reading the engineering detail,
so I can get answers from the right people this week.

**Ticket.** Write `docs/week2/data-findings.md`, one page in plain language,
from the honest read:

- what the sample holds (215 documents, 182 policies, out of about 120,000);
- **no document:** `JVM-HO-22118`;
- **future-dated amendments:** three, dated 2027;
- **wording changes between form editions** that change the answer (roofs,
  matching, seepage, notice, suit deadline), so the right term matters;
- **Polaris and the documents disagree:** `JVM-HO-19307` is cancelled in
  Polaris with no cancellation document, and Polaris already holds
  `JVM-HO-20481`'s amended limits;
- **`JVM-CL-250902`:** the document holds a limit the claim record lost. The
  note must not state the figure.
- what we'll do meanwhile, in one line each (tickets 2 and 5).

It ends with Dana's four open questions:

1. Does the policy document count as the "archived Polaris form" for
   `JVM-CL-250902`'s missing limit, or does "never quote it" stand?
2. Are the three 2027 amendments scheduled changes or bad dates, and who can
   confirm with the document store?
3. When Polaris and the documents disagree, which wins?
4. Can an adjuster review the caller-worded test cases (ticket 7)?

**Done when**

- The note fits on one page, has no policyholder names or addresses, and
  states no figure for `JVM-CL-250902`.
- It links to the honest read and the spec for detail.
- It has been sent to Dana, and her answers, when they come, are recorded in
  the note with the date. Answers that change a rule (question 1 or 3) get an
  ADR.
