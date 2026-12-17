# 7b. A PASS or MISS line for every caller case, and a decision on every miss

Part of the [Week 2 spec](../week2/spec.md). Split from
[ticket 7](week2-07-caller-cases.md); the cases are in
[ticket 7a](week2-07a-caller-cases.md).

**Who it helps.** Dana, and the adjusters reading the report. They see which kinds of
question the search gets right and which it misses, so they know when to trust it and
when to open the policy themselves. One average score would hide the misses.

**What changes for them.** `uv run python -m scripts.caller_cases` asks every case and
prints one line per case: case ID, PASS or MISS, search mode (meaning-based or
word-match fallback), what came back first and at what rank, and why a MISS missed. A
rejected AI answer is named by fixed rule codes; the answer text is never printed or
logged. Totals and the estimated cost come after the lines, never instead of them.

**Done when**

- The report prints one line per case with a key and with `--no-key`, and runs apart
  from `pytest`, which still needs no key. **Done.**
- Totals come after the lines. **Done.**
- A figure on an unmigrated claim (`JVM-CL-250902`) fails the whole run, not one case;
  a document amount under its label ([ticket 9](week2-09-document-amounts.md)) doesn't.
  **Done.**
- Every miss has a decision: fix, accept, or change the case. **Done**, below; the
  decisions are proposals until Jo's adjuster confirms the cases (ticket 7a).

## Recorded runs

| Run | PASS / MISS | AI answers shown | Rejected | Gateway errors | Figures on `JVM-CL-250902` |
| --- | --- | --- | --- | --- | --- |
| 2026-12-16, no key (word matches) | 18 / 10 | 0 | n/a | n/a | 0 |
| 2026-12-16, key | 24 / 4 | 9 | 16 | 3 | 0 |
| 2026-12-17, key, checks loosened ([Rejections](#rejections)) | 24 / 4 | 23 | 5 | 0 | 0 |

No run returned another policy, term or version, or showed a must-not-say phrase. The
last run cost an estimated $0.0022. The casual-phrase and `JVM-CL-250902` cases were run
again with a key after ticket 9 (11 PASS, 1 MISS); see
[ticket 9](week2-09-document-amounts.md#run-with-a-key).

## Misses and decisions

With a key (2026-12-17):

| MISS | Why it missed | Decision |
| --- | --- | --- |
| `item-02` | "Bikes": Personal property (Coverage C) ranked 7, and 5 are shown. | **Fix** in a follow-up. |
| `item-03` | "Hotel": Loss of use (Coverage D) ranked 20. | **Fix** in the same follow-up. |
| `ded-02` | "Out of my own pocket": Deductibles ranked 15; the Conditions wording on deductibles came first. | **Change the case**: expect the Conditions wording; the figure comes from the coverage snapshot. |
| `limit-01` | The Declarations passage was shown, which the case forbade. | **Resolved** by ticket 9: the case forbids no section; it passed on 2026-12-17. |

Without a key (2026-12-16), seven more cases missed. All seven pass with a key.

- `ded-01`, `notice-02`, `notice-03`, `auto-03`: the caller's word isn't the policy's
  ("crash" for "accident", "sue" for "suit"). **Accept**: a whole-word match can't know
  two words mean the same, and the page says it is showing word matches.
- `roof-02`: the right section ranked 7, with common words outweighing "roof". **Fix**
  the word match so rarer words count for more.
- `amend-01`, `limit-03`: "house" is "dwelling" in the limits table. **Change the case**
  to expect the coverage snapshot, since a limit comes only from there.

**Follow-up (not in this ticket):** rank Personal property (Coverage C) and Loss of use
(Coverage D) higher for caller words such as "bikes" and "hotel" (`item-02`, `item-03`).

## Rejections

The first keyed run showed only 9 AI answers. Three rules were loosened, each with tests
that the unsafe version is still rejected (`tests/test_answer_check_rules.py`):

- a bare duty or deadline citing a policy passage is shown as "The policy says: ...";
- on unmigrated coverage, a grounded report may give a passage's time limits and say a
  cause is not covered;
- on migrated coverage, the snapshot's figure may be given without the word "limit".

Passages also reach the model with amounts masked, and the prompt lists the sources it
may cite. None of this lets through a decision word, a recommended amount or a figure on
`JVM-CL-250902`.

Rejections kept on purpose: `item-01` (says whether this claim is covered, ADR 0002),
`roof-02` (applies settlement wording to this roof), `auto-01` and `auto-02` (name this
car in a coverage line), `nodoc-02` (policy wording with no document on file).

A person still has to read the AI answers: the checks are pattern rules and don't say an
answer is right.
