# Honest read of the inherited system

Written for Dana at the end of Week 1. It says what we found in Loss Desk, why it
matters to the claims desk, and what we would do about it. Everything below was
reproduced on a local copy with fictional data; nothing touched a live system.

Companion documents: [what Week 1 delivered](spec.md) and
[the proposed next tickets](next-tickets.md).

## 1. The migrated claims are not clean

When claims moved off the old AS400 system in January 2026, several things came
across incomplete. Two pre-migration claims show all of it: `JVM-CL-250871`
(hail, approved) and `JVM-CL-250902` (water seepage, denied).

**What we found**

- **Zero means "not migrated", not $0.** Old-generation coverage stores a missing
  limit or deductible as `0`. On `JVM-CL-250902` both the dwelling limit and the
  deductible are `0`. The real figures are only on the archived Polaris form.
  `JVM-CL-250871` migrated properly ($338,000 dwelling, $1,500 deductible), so
  you can't assume every old claim is broken or that every old claim is fine.
- **A placeholder case reference.** `JVM-CL-250902` carries `AS400-000000`, a
  filler value, not a real legacy case number. Anyone searching the old system
  for it will find nothing useful.
- **Evidence fingerprints were never finished.** A job that computes a checksum
  for each migrated document paused when the document-store export licence
  lapsed. It has done 1 of 3 records. The other two show "Awaiting backfill", so
  we can't prove those documents are unchanged since migration.
- **Migration stamps inside the evidence text.** Every migrated note starts with
  `[AS400 DMS migration 2026-01-15]`. It's noise to a reader and can mislead a
  model into treating it as part of the evidence.
- **The middle of each claim's history is gone.** Each migrated claim jumps
  straight from "created" to the decision. Who reviewed it, and when it moved
  between states, was not migrated.

**Why it matters to the desk.** An adjuster or a tool can read `0` as "no
coverage" and get a claim badly wrong. Reopening or disputing an old claim means
going back to paper and Polaris, because the system doesn't hold the full story.

**What we'd do.** Keep treating `0` as "not migrated" everywhere; the new summary
already says so plainly and never shows a number (see the [spec](spec.md)). Ask
whether the checksum backfill can resume, and list which old claims have a
missing limit so the desk knows where the paper trail is needed.

## 2. The contractor's "AI summary" was a placeholder nobody could see

**What we found.** The previous contractor left a summary component wired into
the app, but no screen ever called it, and it wasn't a model: it just cut the
input text off after a set number of words. Before Week 1, the claim page showed
the one-line loss description and the raw evidence notes, and nothing pulled
them together.

**Why it matters.** Anything described as "already built" needs checking
before anyone relies on it.

**What we'd do.** Done in Week 1: a real three-part summary on the claim page,
with that placeholder kept only as the clearly labelled backup when the model
isn't available. The checks on the model's answers are pattern rules that fall
back to the non-AI view when they trip; they reduce the chance of a badly worded
answer but can't rule it out, so a person still reads the evidence before
deciding.

## 3. A storm morning: duplicate and changed partner reports

We replayed the recorded wind-event traffic from the roadside partner bridge.

**What we found.** Of 8 submissions, 3 became new claims and 3 were rejected
(expired policy, retired cause code, wrong date format). One was an exact
repeat, which the system quietly matched to the existing claim. One was a
repeat with changed content: the partner's second call for the same report said
"the bedroom ceiling is now sagging". The system refused it as a conflict and
wrote only an audit entry.

**Why it matters to the desk.** Exact repeats are invisible, so queue counts look
normal. A worse damage report can stall in an audit log the adjuster never sees,
while the claim still holds the milder first version.

**What we'd do.** Decide who reviews a changed second report and how it reaches
the adjuster. For example, add it to the claim as new evidence awaiting review,
without changing the partner's frozen message format.

## 4. A bad line in the overnight policy file

We applied Polaris extract 43.

**What we found.** 4 of 5 rows applied and 1 was set aside ("quarantined")
because its date had month 13. The same file cancelled policy `JVM-HO-19307`.
Its open claim `JVM-CL-260016` keeps going against the coverage frozen at first
notice and shows a note that the policy has since changed. A new report against
that policy is now refused. The quarantine log keeps the raw rejected line,
which includes a policyholder's name and address.

**Why it matters.** The quarantined policy simply didn't update overnight.
Nobody on the desk is told; only the technical lead's System page shows it.

**What we'd do.** Make sure someone owns the quarantine log each morning and
re-requests bad rows from Polaris. Check whether the raw name and address need
to sit in that log at all.

## 5. A crash during payment sending creates a second payment line

We approved a test claim and interrupted the payment sender halfway through.

**What we found.** The payment was written to the outgoing ledger, then the
sender stopped before marking it sent. On restart it sent the same payment
again. The ledger now holds two lines for one payment (`JVM-PI-000002`,
attempts 1 and 2).

**Why it matters to the desk.** This is by design. The receiving system is
supposed to ignore the second copy because both lines carry the same payment ID.
If payments doesn't actually do that, a policyholder gets paid twice.

**What we'd do.** Get written confirmation from the payments team that they
de-duplicate on the payment ID, and add a check that flags any repeated ID in
the ledger.

## 6. The claim page header shows the old AS400 case number

**What we found.** Every claim page shows a "Legacy case" field with the AS400
reference, including the `AS400-000000` filler. We keep those references out of
the model and the logs. The page still shows them to every role, and the
payment message to the payments team also carries them.

**Why it matters.** It's clutter for most of the desk, and the filler value
looks like real data. Removing it from the page is easy; removing it from the
payment message isn't, because payments may depend on it.

**What we'd do.** Hide it from the header if you agree, and leave the payment
message alone until payments says otherwise.

## 7. There is no supervisor role

**What we found.** The roles are service rep, adjuster, evidence reviewer and
technical lead. The brief describes a supervisor; the system has none, and we
didn't invent one.

**Why it matters.** Nobody can see "all open claims at a glance" on a surge
morning. Each person works claim by claim.

**What we'd do.** Ask you what a supervisor should see and be allowed to do,
then build a read-only queue view first.

## 8. The role picker is not a real login

**What we found.** You choose who you are from a list, and the app believes
you. It's a local demo convenience. The server checks each action against the
chosen role, but nothing checks who's actually at the keyboard.

**Why it matters.** Fine for a local demo, not acceptable with real people or
real claims. The audit trail is only as true as the login behind it.

**What we'd do.** Before any real use, connect it to Juniper Vale's company
sign-in and map roles from there.

## 9. Setting up on Windows trips people up

**What we found.** Two setup problems cost time on day one:

- On Python 3.15, one dependency (`pyyaml`) fails to build on Windows. Python
  3.13 works.
- Git on Windows converts line endings by default. That changes file
  fingerprints and makes the handoff test fail, though nothing is actually wrong.
  The fix is `core.autocrlf false`.

**Why it matters.** A new engineer can lose half a day before they see the app.

**What we'd do.** Put both fixes at the top of the README's setup steps. They're
already recorded in the team notes.

## What worried me most

1. **A worse damage report can disappear into an audit log.** When the partner
   resends a report with more damage, the adjuster isn't told and the claim
   keeps the milder version.
2. **A missing limit stored as `0` reads like "no coverage".** Any screen, report
   or tool that forgets this rule can misstate coverage on an old claim. The
   new summary handles it, but the data itself is still wrong.
3. **Safe crash recovery depends on payments ignoring duplicates.** A crash
   while sending payments writes a second payment line. That's only safe if the
   payments team really discards repeats, and we haven't seen proof that they
   do.
