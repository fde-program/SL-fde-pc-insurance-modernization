# Next tickets after Week 1

Proposed user stories for the next round of work, in suggested order. Each has
a "Done when" so we all agree on finished. Background:
[honest read](honest-read.md) and [Week 1 spec](spec.md).

## 1. Confirm Nova Lite prices against the live pricing page

**Story.** As Dana, I want the cost figures we report to match what AWS
actually charges, so budget conversations rest on real numbers.

**Ticket.** Check the on-demand input and output prices for
`us.amazon.nova-lite-v1:0` in our region on the current Bedrock pricing page.
Compare them with `INPUT_USD_PER_1K` and `OUTPUT_USD_PER_1K` in
`app/modernization/bedrock.py`, and record the check date next to the
constants.

**Done when**

- Both prices match the live page, or are corrected and the cost test updated.
- The comment in `bedrock.py` names the region and the date checked.
- The spec's cost figure (about $0.000045 per summary) is re-measured from the
  log lines and updated if it changed.

## 2. Build a small evaluation set of claims with expected summaries

**Story.** As an adjuster, I want to know the summary has been checked against
claims we know well, so I can trust it before I rely on it.

**Ticket.** Pick 8–12 seed claims covering hail, water, auto, a pre-migration
claim with a missing limit (`JVM-CL-250902`), an unreviewed note and a rejected
note. For each, write the facts a correct summary must contain and the things
it must never say. Add a script that runs the live model on them and reports
pass/fail per claim.

**Done when**

- The cases live in `training/evaluation/` and Dana or an adjuster has
  reviewed the expected facts.
- The script prints, per claim: lines cited, required facts found, forbidden
  statements found, fallback used, cost.
- `JVM-CL-250902` passes with no dollar figure for the dwelling limit.
- The normal test suite still needs no key; the evaluation script is run
  separately.

## 3. Cache summaries so a reload doesn't call the model again

**Story.** As an adjuster, I want the summary to load instantly when I come
back to a claim, and as Dana I don't want to pay for the same summary twice.

**Ticket.** Store each summary along with a fingerprint of what it was built
from (evidence numbers, statuses, text, coverage snapshot, prompt version). On
page load, reuse it if the fingerprint matches; rebuild only when the evidence
or coverage changes.

**Done when**

- Reloading an unchanged claim makes no model call (proven by a test with a
  fake gateway that counts calls).
- Adding, verifying or rejecting evidence produces a fresh summary on the next
  view.
- The fallback summary isn't cached as if it were a model summary, so the
  model is retried next time.
- The log line still appears for new summaries and says nothing new.

## 4. "This line is wrong" feedback button

**Story.** As an adjuster, when a summary line misstates the evidence, I want
to flag it in one click, so the team can fix the cause and I'm not the only one
who knows.

**Ticket.** Add a small button on each summary line that records: claim
number, which line, its cited source, who flagged it, when, and an optional
short reason. Show the technical lead a list of flagged lines.

**Done when**

- Any role that can read the claim can flag a line; the server checks the role
  and the CSRF token like every other form.
- The flag is stored and audited; the summary itself is unchanged.
- No policyholder name, address or AS400 reference is copied into the flag
  record or the log.
- The technical lead can see the flagged lines with their claim and source.

## 5. Supervisor queue view for a surge morning

**Story.** As a supervisor on the morning after a storm, I want one screen
listing every open claim with its short summary and gaps, so I can see what
came in overnight and where to send people first.

**Ticket.** Depends on Dana's answer about a supervisor role (spec, question 1)
and on ticket 3 (caching), so the view doesn't call the model once per row on
every load. Start read-only: open claims, status, loss type, first line of each
summary section, count of gaps, and a flag for changed partner reports.

**Done when**

- Dana has agreed what a supervisor may see and do, and the role exists with a
  server-side permission check and tests that call it directly.
- After replaying the surge script, the view lists every open claim including
  the new ones, and shows the changed `RB-7731` report as needing attention.
- The page loads without a model call for claims already summarized.
- The view has no buttons that decide, approve or pay.

## 6. Hide the AS400 reference from the claim header (if Dana agrees)

**Story.** As an adjuster, I don't want an old system's case number, or a
filler value like `AS400-000000`, in the claim header, where it looks like
something I should act on.

**Ticket.** Only if Dana agrees (spec, question 2). Remove the "Legacy case"
field from the claim page header. Leave the stored value, the payment message
and the technical lead's view unchanged, since payments may depend on it.

**Done when**

- Dana's decision is recorded in this document or an ADR.
- No claim page shows an `AS400-` value to non-technical roles (page test
  checks `JVM-CL-250902` and a modern claim).
- The payment instruction format is unchanged and its tests still pass.
