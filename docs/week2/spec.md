# Week 2 spec: answers from the right policy document

What Week 2 will build, the rules it must keep, how we'll know it works, and
what we need from Dana. Background: [Week 2 honest read](honest-read.md).
Tickets: listed at the end, one file each in [docs/tickets](../tickets/).

## Problem

An adjuster or service rep often needs the policy wording, not just the
evidence: is a detached garage under Coverage B, what does the policy say about
old roofs, how long does the policyholder have to give notice. Today none of
that is reachable. "Ask about this claim" searches only the claim's evidence
notes, and the keyword fallback matches word fragments ("the" inside
"sheathing"). The 215 policy documents in `fixtures/policy_documents/` are not
loaded at all.

Pointing a search at those documents naively would make things worse, not
better (see the [honest read](honest-read.md)):

- **Wrong policy.** 182 policies share near-identical wording. An unfiltered
  search returned other customers' policies first every time.
- **Wrong version.** `JVM-CL-260014`'s policy was amended four days after the
  loss. "Newest wins" picks the amendment. Three amendments are dated 2027.
- **Wrong edition.** Older terms use form JV-HO 3 (07/19), whose rules on
  roofs, matching, seepage, notice and suit deadlines differ from (01/24).
- **Personal details.** Every document opens with the named insured and the
  property or garaging address.
- **A figure we must never quote.** `JVM-CL-250902`'s coverage is not migrated,
  but its policy document states a dwelling limit.

## What we'll build

1. **Policy passages.** Every document split into passages by section, each
   keeping its document ID, policy number, section, term and effective date.
   Name and address are removed when the passage is made, so no later step can
   leak them. ([Ticket 1](../tickets/week2-01-policy-passages.md))
2. **The right document for a claim.** Same policy number as the claim, and the
   latest version whose effective date is on or before the loss date. Never
   "newest wins", never a future-dated amendment. If nothing qualifies, the
   answer says so. ([Ticket 2](../tickets/week2-02-document-for-claim.md))
3. **Search by meaning.** Bedrock embeddings, built once and cached. With no
   key, a clearly labelled local fallback that matches whole words only.
   ([Ticket 3](../tickets/week2-03-meaning-search.md))
4. **Cited passages.** Every answer line that uses policy wording cites the
   exact document and passage, and the link opens that passage.
   ([Ticket 4](../tickets/week2-04-passage-citations.md))
5. **No coverage figures from documents on unmigrated claims.** Coverage
   numbers come only from `app/legacy/coverage.py`.
   ([Ticket 5](../tickets/week2-05-unmigrated-coverage.md))
6. **A test that search cannot cross policies.**
   ([Ticket 6](../tickets/week2-06-no-cross-policy.md))
7. **20 to 30 caller-worded test cases** with a pass or miss line for each.
   ([Ticket 7](../tickets/week2-07-caller-cases.md))
8. **A short data findings note for Dana** with her four open questions.
   ([Ticket 8](../tickets/week2-08-data-findings-note.md))

Search stays inside one claim's own records: its evidence notes, its coverage
snapshot, and the one policy document chosen for its loss date. Nothing else is
a candidate.

## Rules that don't change

These carry over from Week 1 and CLAUDE.md and apply to policy text too:

- **Humans decide claims (ADR 0002).** An answer may report what the wording
  says ("The policy says damage from a branch thrown by wind is covered as
  windstorm"). It may not apply the wording to this loss ("This loss is
  covered", "The garage falls under Coverage B, so you'll be paid"), recommend
  a decision or suggest an amount.
- **No name, address or `AS400-*` reference** reaches a model, an embedding
  call or a log. The question text and answers are never logged.
- **Coverage numbers come only from `app/legacy/coverage.py`.** A
  generation-1 `0` means "not migrated, check Polaris", never $0.
- **Never quote a dwelling limit for `JVM-CL-250902`.** Say plainly that the
  records don't hold it.
- **Every line cites its source**, and a citation must point to something
  belonging to this claim: its evidence, its coverage snapshot, or a passage in
  its chosen policy document.
- **No key, no problem.** Without `AWS_BEARER_TOKEN_BEDROCK` the labelled local
  fallback runs, and tests never need a key.

## Order

Tickets 1 and 2 first; everything else builds on them. Ticket 6 lands with
ticket 2, so the cross-policy test exists before any search does. Then 3, 5
and 4. Ticket 7's cases can be drafted from day one and run once 3 lands.
Ticket 8 goes to Dana this week, since tickets 2 and 5 depend on her answers.

## Success measures

| Measure | Target | How we check |
| --- | --- | --- |
| Right document for the loss date | 100% of document-choice cases | Ticket 2 tests and the document-choice cases in ticket 7 |
| Results from another policy | Zero, ever | Ticket 6 test, run on every build |
| Caller-worded questions answered from the right passage | Report per case; review every miss. Aim for at least 20 of 25 with a key. | Ticket 7 report, run with and without a key |
| Coverage figures shown for unmigrated claims | Zero | Ticket 5 tests on `JVM-CL-250902` |
| Name or address in model input, embedding input or logs | Zero | Ticket 1 tests scan every passage and every log line |
| Embedding calls when the corpus hasn't changed | Zero | Ticket 3 test with a counting fake |
| Cost | Building the index: the corpus is about 170,000 words (roughly 250,000 tokens), a few cents at most; per question: one short embedding call | `cost_usd` on the log line; prices confirmed on the live Bedrock pricing page |

We report every case, not one average. An average hides the one case that
quotes the wrong limit.

## Not in scope

- Reading or showing documents outside the claim context (a policy search
  page, comparisons across policies).
- Changing claim decisions, payments or the Polaris mirror import.
- Fixing the documents themselves (future-dated amendments, missing cancellation
  documents). We report them in ticket 8; the document store team owns them.
- A vector database. About 2,000 passages fit in a cached local file.

## Open questions for Dana

These come from the [honest read](honest-read.md) and go to Dana in ticket 8:

1. **`JVM-CL-250902`:** does the policy document count as the "archived
   Polaris form" for the missing dwelling limit, or does the rule "never quote
   it" stand? Until Dana answers, the rule stands (ticket 5).
2. **The three 2027 amendments:** scheduled changes or bad dates? Until we
   know, they are never chosen (ticket 2).
3. **When Polaris and the documents disagree, which wins?** `JVM-HO-19307` is
   cancelled in Polaris extract 43 but has no cancellation document.
4. **Can an adjuster review the caller-worded cases** in ticket 7, with the
   expected document, section and version for each?
