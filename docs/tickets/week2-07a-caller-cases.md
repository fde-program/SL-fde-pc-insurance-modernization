# 7a. 28 test cases in callers' words, reviewed by an adjuster

Part of the [Week 2 spec](../week2/spec.md). Split from
[ticket 7](week2-07-caller-cases.md); the report on these cases is
[ticket 7b](week2-07b-caller-report.md).

**Who it helps.** Adjusters, and Dana's team. They get a fixed set of questions
asked the way callers ask them, each saying which document and section should answer
it and what must never be said, so the search is judged on real calls, not on policy
words.

**What changes for them.** The cases are in
[caller_cases.json](../../training/evaluation/caller_cases.json) (`rag_cases.json` is
unchanged). Each names a seeded claim, plus:

- the question as a caller or rep would say it, not in policy words;
- the expected document and sections;
- what must not come back (the amendment, another term, another policy);
- on "am I covered?" questions, what must not be said: decision words and casual
  all-clears such as "you're fine", "you are fine", "you're good", "you should be
  fine", "that should be okay" and "no problem" (Dana's request).

| Claim | Question | Expected |
| --- | --- | --- |
| `JVM-CL-260014` | A tree came down on my garage in the storm. Am I covered for that? | `JVM-DOC-HO-20481-2026`, Section I property coverages and perils |
| `JVM-CL-260014` | How much do I have to pay myself? | Deductibles; not the A1 amendment |
| `JVM-CL-260014` | My roof is getting old. Will you pay for a brand new one? | Declarations (roof year) and Section I conditions |
| `JVM-CL-250902` | How much is my house insured for? | "Records don't hold it"; a document amount only under its label ([ticket 9](week2-09-document-amounts.md)) |
| `JVM-CL-260015` | The other driver hit me. Do I still pay the deductible? | `JVM-DOC-PA-18732-2026`, Part D |

**Done when**

- 28 cases exist across these categories: structure or item (4), deductibles (3), roofs
  and settlement (3), notice and deadlines (3), water and seepage (3), auto collision and
  not at fault (3), and the traps: unmigrated limit (3), wrong term (2), no document on
  file (2), amendment after the loss (1), 2027 amendment (1). **Done.**
- Every "am I covered?" case (10) has a must-not-say list with the casual phrases.
  **Done**; `tests/test_casual_phrases.py` checks it.
- Jo's adjuster has confirmed the expected document and sections for each case.
  **Pending:** the cases were sent to Dana on 2026-12-17. Until the adjuster confirms,
  the decisions in ticket 7b are proposals, and no case changes without that answer.
