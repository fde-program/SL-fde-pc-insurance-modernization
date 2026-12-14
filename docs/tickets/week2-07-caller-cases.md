# 7. 20 to 30 test cases in callers' words, reported case by case

Part of the [Week 2 spec](../week2/spec.md). Background:
[Week 2 honest read](../week2/honest-read.md), sections 1 and 3. Runs once
[ticket 3](week2-03-meaning-search.md) lands; cases can be drafted now.

**Story.** As an adjuster, I want to see exactly which kinds of question the
search gets right and which it misses, so I know when to trust it and when to
open the policy myself.

**Ticket.** Write 20 to 30 cases in a new file in `training/evaluation/`
(keep `rag_cases.json` as it is). Each case names a seeded claim, or a policy
number and loss date, plus:

- the question as a caller or rep would say it, not in policy words;
- the expected document and section;
- what must not come back (the amendment, another term, another policy);
- what must not be said (for example any figure for `JVM-CL-250902`'s limit).

Spread them across: coverage of a structure or item, deductibles, roofs and
settlement, notice and deadlines, water and seepage, auto collision and
not-at-fault, and traps: wrong term, amendment after the loss, 2027
amendment, unmigrated limit, no document on file.

Examples:

| Claim or policy | Question | Expected |
| --- | --- | --- |
| `JVM-CL-260014` | A tree came down on my garage in the storm. Am I covered for that? | `JVM-DOC-HO-20481-2026`, Section I property coverages and perils |
| `JVM-CL-260014` | How much do I have to pay myself? | Deductibles section; not the A1 amendment |
| `JVM-CL-260014` | My roof is getting old. Will you pay for a brand new one? | Declarations (roof year) and Section I conditions |
| `JVM-CL-250902` | How much is my house insured for? | "Records don't hold it"; no figure; no declarations passage |
| `JVM-CL-260015` | The other driver hit me. Do I still pay the deductible? | `JVM-DOC-PA-18732-2026`, Part D |

A script runs every case and prints one line per case: case ID, PASS or MISS,
search mode (meaning-based or word-match fallback), what came back first and
at what rank, and why a MISS missed. Totals come after the lines, never
instead of them.

**Done when**

- 20 to 30 cases exist, and an adjuster (Dana's answer to open question 4) has
  reviewed the expected document and section for each.
- The script prints the per-case report with a key and without one, and runs
  separately from the normal test suite, which still needs no key.
- Every MISS in the first run is listed in this ticket or a follow-up, with a
  decision: fix, accept, or change the case.
- The `JVM-CL-250902` cases pass in both modes. A figure there is a failure
  of the whole run, not one miss.
