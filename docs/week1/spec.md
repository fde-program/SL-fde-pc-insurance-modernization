# Week 1 spec: the claim summary

What Week 1 delivered, how we'll know it's working, and what we need from Dana.
Background: [honest read of the inherited system](honest-read.md). Next:
[proposed tickets](next-tickets.md).

## Problem

Before deciding a claim, an adjuster has to open and read every evidence note
and work out the coverage themselves, including old claims where a missing
limit is stored as `0`. That's slow, and it's easy to misread an old claim.

## What we built

**A three-part summary on every claim page**, visible to every role that can
read the claim:

1. **What the evidence says:** one short line per point, from the evidence notes.
2. **Coverage and limits:** built directly from the claim's frozen coverage
   snapshot, never by a model. A missing old-generation limit or deductible
   reads "not migrated from Polaris and must be checked in the archived Polaris
   form. The records here do not hold it." No number is shown.
3. **What's missing or unclear:** evidence not yet reviewed or rejected in
   review, evidence still awaiting its checksum, coverage that wasn't migrated,
   and any point the model flagged as unclear.

**Evidence links.** Every line names the record it came from (an evidence
number, the coverage snapshot or the evidence register) and links to it on the
page.

**Model: Amazon Bedrock, Nova Lite** (`us.amazon.nova-lite-v1:0`), called from
the server with about an 8-second timeout. If there is no key, the call fails or
times out, or the answer fails the checks below, the page shows the basic
summary under a clear label: "AI summary unavailable. Showing the basic summary
(not AI)." The desk can always work.

**Redaction before sending.** The model never receives the policyholder's name
or address, the claim location, the AS400 case reference or the decision
reason. Any of these that appear inside evidence text are masked, and the
`[AS400 DMS migration …]` stamps are stripped.

**Output checks before showing.** Each model line must cite exactly one
evidence number on this claim. The whole answer is rejected, and the basic
summary shown instead, if it:

- recommends approving, denying or paying (humans decide, ADR 0002);
- states a dollar amount that the cited note doesn't contain;
- cites nothing usable.

**Safe logging.** One log line per summary, holding only the claim number,
model, estimated cost and whether the fallback ran. No model text, no errors,
no personal details, no key. It shows on the console when the app is started
with `run.py`.

**Not in scope:** no new roles, no changes to claim decisions or payments, no
summary of more than one claim at once.

## Success measures

| Measure | Target | How we check |
| --- | --- | --- |
| Notes replaced per claim | An adjuster gets the picture from the summary without opening every note; target: open at most the notes the summary flags | Ride-along with adjusters on 5–10 claims; count notes opened with and without the summary. Not instrumented yet. |
| Every line cited | 100% of lines shown | Enforced by the output checks; covered by automated tests |
| Guessed numbers on `JVM-CL-250902` | Zero | Coverage never comes from the model; a test feeds a model answer claiming "$0" and confirms it's rejected |
| Fallback rate | Track weekly; investigate if over 10% with a key set | Count `fallback=True` in the summary log lines |
| Cost per summary | About $0.000045 per summary (measured live), about $0.05 per 1,000 | `cost_usd` in the log lines; prices in `app/modernization/bedrock.py` still to be confirmed against the live pricing page |

Asking a question with "Ask about this claim" currently triggers two model calls (the answer, plus the summary when the page reloads), about $0.00009, until summary caching lands ([next tickets](next-tickets.md), item 3).

## Open questions for Dana

1. **Do you want a supervisor role?** The brief mentions a supervisor; the
   system has none. If yes: what should a supervisor see, and may they do
   anything beyond read?
2. **Should the AS400 case reference leave the claim page header?** It's
   clutter, and the `AS400-000000` filler looks like real data.
3. **Who reviews a changed second report from the partner bridge?** Today it's
   only an audit entry (see the honest read, section 3).
4. **Is "notes replaced per claim" the right headline measure**, and can we sit
   with two or three adjusters to measure it?
5. **What fallback rate is acceptable** before you'd want us to look at it?
