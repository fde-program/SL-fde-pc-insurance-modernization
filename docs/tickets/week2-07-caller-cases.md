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

## First run

Run on 2026-12-16 with no key, so every search matched whole words:
`uv run python -m scripts.caller_cases --no-key`. The cases are in
[caller_cases.json](../../training/evaluation/caller_cases.json).

**Result: 18 PASS, 10 MISS, 28 cases.** No figure was shown on `JVM-CL-250902`, and
no case used another policy, term or version. All ten misses are about finding the
right section inside the right document.

**Adjuster review: pending.** Dana: Jo's adjuster reviews the expected document and
section for each case by Thursday (2026-12-17). The decisions below are proposals until
then. No case was changed after this run.

| MISS | Why it missed | Decision |
| --- | --- | --- |
| `item-02` | "Bikes" shares no word with the personal property wording. | Accept without a key. Check with a key. |
| `item-03` | "Hotel" and "sleep at home" share no word with the loss of use wording. | Accept without a key. Check with a key. |
| `ded-01` | "Pay myself" is never called a deductible. The Conditions wording on deductibles came first, but not the Deductibles section. | Accept without a key. Check with a key. |
| `ded-02` | Same as `ded-01`, with "out of my own pocket". | Accept without a key. Check with a key. |
| `roof-02` | The right section ranked 7, and 5 are shown. Every matched word counts the same, so "one" and "year" in the suit deadline beat "roof". | **Fix** in a follow-up: let rarer words count for more in the word match. |
| `notice-02` | "Sue" is "suit" in the policy. Nothing came back. | Accept without a key. Check with a key. |
| `notice-03` | "Crash" is "accident" in the policy. Nothing came back. | Accept without a key. Check with a key. |
| `auto-03` | "Bumped" and "hurt" share no word with the liability wording. | Accept without a key. Check with a key. |
| `amend-01` | "House" is "dwelling" in the limits table. | **Change the case**, if the adjuster agrees: expect the claim's coverage snapshot. A limit comes only from there, never from the document. Keep the check that the amendment doesn't come back. |
| `limit-03` | Same as `amend-01`. | **Change the case**, the same way. |

"Accept" means a whole-word match can't know that two different words mean the same
thing. The page already says it is showing word matches. If one of these still misses
with a key, the decision has to be made again.

**What this run doesn't show**

- **No AI answer was produced**, so the must-not-say lists on the "am I covered?" cases
  were checked only against quoted records. They need a run with a key.
- **"Any amount" applies to what the app says itself**, not to a quoted record such as a
  repair estimate.
- **Some passes are thin.** In `item-01`, Coverage B was the last of the five records
  shown, level with others on one shared word.

**Still open before this ticket is done:** the adjuster review, and a run with a key.
