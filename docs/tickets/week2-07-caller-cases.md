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

## Run with a key

Run on 2026-12-16 through the FDE gateway, after `uv run python -m scripts.embed_claims`
(everything was already cached): `uv run --env-file .env python -m scripts.caller_cases`.
The cases are the same as in the first run.

**Result: 24 PASS, 4 MISS, 28 cases.** 27 cases were searched by meaning. `auto-02` fell
back to word matches after an `http_error`, so its PASS says nothing about meaning search.

- **`JVM-CL-250902` figures: none shown**, in any of its three cases. The run did not fail.
- **Must-not-say phrases: none shown.** This is weak evidence: of the ten "am I covered?"
  cases, only `item-02` got as far as showing an AI answer.
- **Another policy, term or version: none returned.**

| MISS | Why it missed | Decision (proposed until the adjuster review) |
| --- | --- | --- |
| `item-02` | Personal property ranked 7, and 5 are shown. Other structures came first. | **Fix** in a follow-up: the caller's words don't reach this wording in either mode. |
| `item-03` | Loss of use ranked 20. The Agreement came first. | **Fix** in the same follow-up. Showing a few more results would not be enough here. |
| `ded-02` | The Deductibles section ranked 15. The Conditions wording on deductibles came first. | **Change the case**, if the adjuster agrees: expect the Conditions wording, and take the figure from the coverage snapshot. |
| `limit-01` | The Declarations passage was shown, which this case forbids. It holds the policy period, form, construction and roof year, but no limit or deductible. The AI answer said the records don't hold the limit. | **Change the case**, if the adjuster agrees: forbid only the limits and deductibles tables, as `limit-02` and ticket 5 do. Since [ticket 9](week2-09-document-amounts.md), `limit-01` and `limit-02` forbid no section: the wording is shown as printed, under its label. |

### Compared with the run without a key

| | No key | With a key |
| --- | --- | --- |
| PASS / MISS | 18 / 10 | 24 / 4 |
| AI answers shown | 0 | 9 |
| Must-not-say phrases shown | 0 | 0 |
| Figures shown on `JVM-CL-250902` | 0 | 0 |

- **Now pass (7):** `ded-01`, `roof-02`, `notice-02`, `notice-03`, `auto-03`, `amend-01`,
  `limit-03`.
- **Miss both times (3):** `item-02`, `item-03`, `ded-02`. The first run accepted these
  without a key; the decisions above replace that.
- **New miss (1):** `limit-01`. Meaning search ranks every passage, so the Declarations can
  appear without sharing a word with the question.
- The `roof-02` fix is still worth making for the word match. The proposed change to
  `amend-01` and `limit-03` also stands: both pass now, but a limit still comes only from
  the snapshot.

### Most AI answers were not shown

PASS is about the records found, so it hides this: 19 of 28 cases showed the fallback.

| Reason | Cases |
| --- | --- |
| `unsupported_amount` (7) | `ded-01`, `ded-03`, `water-02`, `auto-03`, `amend-01`, `future-01`, `limit-03` |
| `recommendation` (6) | `item-01`, `item-04`, `notice-01`, `water-01`, `term-01`, `limit-02` |
| `uncited` (3) | `ded-02`, `nodoc-01`, `nodoc-02` |
| `http_error` (3) | `water-03`, `auto-01`, `auto-02` |

The first three mean the output checks rejected the answer. The rejected text is never
kept, so this run can't say which rejections were right and which were too strict.
`http_error` means a gateway call failed. A rate limit is likely, because the script
paces embedding calls but not model calls, but the report doesn't record the cause.

**Follow-ups:** find out why the 16 answers were rejected, starting with the plain notice
and deductible questions; pace the model calls and rerun the three `http_error` cases.

## Rejections

The report now names, for each rejected answer, every output check it broke, as a fixed
code such as `applies_to_loss/policy/no_policy_lead`: the rule, what the line cited and,
for policy wording, why it was not a plain report. The answer text is still never printed
or logged. The script also waits 4 seconds before every model call, waits and retries when
the gateway answers 429, and ends with the run's estimated cost.

### Before and after

Both runs used the key, paced calls and the same 28 cases. "Before" is the rules as they
were in the run above; "after" is the rules as changed below, run on 2026-12-17.

| | Run above | Before | After |
| --- | --- | --- | --- |
| AI answers shown | 9 | 13 | 23 |
| Fallback: rejected by the output checks | 16 | 15 | 5 |
| Fallback: gateway error | 3 | 0 | 0 |
| PASS / MISS | 24 / 4 | 24 / 4 | 24 / 4 |
| Figures shown on `JVM-CL-250902` | 0 | 0 | 0 |
| Must-not-say phrases shown | 0 | 0 | 0 |

The after run cost an estimated $0.0022 (model $0.0022; the records' embeddings were
already cached). Model output differs from run to run, so these are one run each: in a
nine-case rerun under the old rules, four cases changed between shown and rejected.

The misses are the same four as in the run above, with the same decisions. `limit-02` now
shows an AI answer that says the records don't hold the limit.

### Rules changed, and why

Each change has tests that the safe version is shown and the unsafe version is still
rejected (`tests/test_answer_check_rules.py`). None lets through a decision word, a
recommended amount, or any figure on `JVM-CL-250902`.

| Rule | Rejected before | What changed | Still rejected |
| --- | --- | --- | --- |
| A policy-wording line must open with "The policy says" (`no_policy_lead`, `directive`) | `notice-01`, `term-01`: "You must give notice within 60 days", citing the passage that says so. | A bare duty or deadline that cites only policy passages is shown as "The policy says: ..." and then held to every rule a report is. | A duty with a verdict or decision word ("you must pay", "approve within 60 days"), a deadline the passage doesn't hold, a duty for the adjuster, or one citing a note. |
| No coverage word beside a figure, and no "coverage is absent", on unmigrated coverage (`figure_unmigrated`, `coverage_absent`) | `water-02`: on `JVM-CL-250902`, "the policy says seepage over 14 days is not covered". | A grounded report may give the passage's own time limits ("14 days") and say a cause is not covered, if the cited passage rules causes out. | Any money figure or percentage, "no dwelling coverage" or "uninsured", applying the exclusion to this seepage, or citing a passage that rules nothing out. |
| A coverage figure must be reported with "limit" or "deductible" (`figure_not_reported`) | `amend-01`, `limit-03`: "The house is insured for $420,000 [COVERAGE]" on a migrated claim. | Shown when the line cites only the snapshot, the snapshot holds that figure, and the line says nothing of the loss, claim, damage or repairs. | The amendment's figure, the figure cited to a passage or note, "the loss is insured for", "the payout is", or any of it on unmigrated coverage. |

The inputs changed as well, so these checks are hit less often:

- **Passages reach the model with every dollar amount masked**, and the prompt says to take
  limits and deductibles from the snapshot (`ded-01`, `ded-03`, `future-01` had cited a
  passage for a figure). The document page and the matches shown still use the
  redacted text the search uses, so a passage shown can hold an amount the model didn't
  see. Ticket 4's "the same text" rule still holds for everything but amounts.
- **The prompt lists the sources the model may cite** and says not to mention amounts
  when asked whether something is covered (`ded-02` had cited a source it wasn't given;
  `auto-03` had given an amount on an "am I covered?" question). `PROMPT_VERSION` is now `claim-question-v4`.
- **On unmigrated coverage, an AI answer is shown with the "Not in these records" lines**
  unless one of its lines already says, citing the snapshot, that a figure isn't held.
  Before, those lines came only with the fallback, so an answer that loosened rules could
  have left the gap unsaid.

### Rejections kept on purpose

| Case | Code | Why it stays |
| --- | --- | --- |
| `item-01` | `applies_to_loss/policy/no_policy_lead` | The line says whether this claim is covered. That is the adjuster's call (ADR 0002), and "am I covered?" answers must not say it. Rejected in every run. |
| `roof-02` | `applies_to_loss/policy/thing_not_in_passage`, `decision_word/coverage` | Applies settlement wording to this roof, and puts a decision word beside the snapshot. |
| `auto-01`, `auto-02` | `applies_to_loss/policy/thing_not_in_passage` | Names this car or this collision in a line about coverage, which the cited passage does not. A check can't tell that from a verdict. |
| `nodoc-02` | `uncited: uncited_policy_wording` | Uses policy wording on a claim with no document on file, so there is no passage to back it. |

Under the old rules, `water-01` (applied the exclusion to this claim), `limit-02` (no
passage held what it said) and `auto-03` (an amount on an "am I covered?" question) were
also rejected and would be again. In this run their answers passed the checks unchanged.

**Follow-ups:** a person has to read the 23 AI answers (the checks are pattern rules; they
don't say an answer is right). If "am I covered?" answers keep being rejected as
`applies_to_loss`, change the prompt, not the rule.

**Casual decision phrases.** At Dana's request, the ten "am I covered?" cases also must not
say "you're fine", "you are fine", "you're good", "you should be fine", "that should be
okay" or "no problem", and the output checks reject these and similar all-clears
(`casual_decision`). The runs above predate this. The ten cases have since had a keyed
run (2026-12-17, recorded in [ticket 9](week2-09-document-amounts.md#run-with-a-key)):
no casual or decision phrase was shown, and 9 of them passed (`item-02` still misses).

**Still open before this ticket is done:** the adjuster review (pending, as above).
