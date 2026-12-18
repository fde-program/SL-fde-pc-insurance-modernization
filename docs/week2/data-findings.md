# Policy documents: what we found and what we need from you

For Dana, Week 2 (2026-12-14). Two pages at most; the detail is in the
[honest read](honest-read.md) and the plan is in the [spec](spec.md). All data
is fictional.

## What we looked at

The sample of policy documents from the document store: 215 documents covering
182 policies (131 homeowners, 51 auto), out of about 120,000 policies in
Polaris. Each document holds one policy term or one change to it. The documents
themselves are tidy: every one has complete declarations, with no blanks or
placeholder values. The problems are in which document applies, and where
the documents and Polaris disagree.

## What we found

- **One policy has no document.** `JVM-HO-22118` appears only in the Polaris
  file whose row was set aside for a bad date. If a claim came in on it, there
  would be no wording to answer from.
- **Three amendments are dated in the future.** They are dated 2027, so after
  today. They may be scheduled changes or simply wrong dates. Either way, a
  system that always uses the newest document would apply them now.
- **A change four days after a loss.** The policy on `JVM-CL-260014` was amended
  on 10/28/2026 to raise its limits; the loss was on 10/24. The right answer
  uses the policy as it stood on the loss date, not the newest version. Polaris
  already shows the raised limits.
- **Older policies use different wording, and it changes the answer.** Policies
  from 2023 use an older form. Compared with the current form it differs on old
  roofs, on matching undamaged material, on slow leaks, on how soon the
  policyholder must tell us, and on the deadline to sue. Reading the wrong year
  can give the opposite rule.
- **Polaris and the documents disagree.** Polaris cancelled `JVM-HO-19307`, but
  the document store has no cancellation document for it.
- **`JVM-CL-250902`'s missing limit is in its policy document.** The claim
  record stores the limit as "not migrated, check the archived Polaris form".
  The policy document for that year states a dwelling limit. Our rule is never
  to quote a limit for this claim, so this note doesn't either.
- **Every document starts with the policyholder's name and address.** We
  remove them before any text reaches a model or a log.

## What we'll do meanwhile

- Answer only from the document in force on the loss date, and never from an
  amendment dated after it or after today.
- If no document covers the loss date, say so instead of borrowing another
  year's wording.
- Take coverage figures only from the claim's own coverage record. Never show
  a limit or deductible from a document on a claim whose coverage wasn't
  migrated, including `JVM-CL-250902`.
- Report the future-dated amendments and the missing cancellation to the
  document store team. We won't edit the documents ourselves.

## What we need from you

1. **`JVM-CL-250902`:** does the policy document count as the archived Polaris
   form for the missing limit, or does "never quote it" stand? Answered
   2026-12-15: see [Your answers](#your-answers).
2. **The three 2027 amendments:** scheduled changes or wrong dates? Who can
   confirm with the document store? Until then we never use them.
3. **When Polaris and the documents disagree, which one wins?** For example,
   the cancelled policy that has no cancellation document.
4. **Can an adjuster review 20 to 30 test questions** written the way callers
   speak, with the part of the policy each should be answered from?

The next seven decide where policy search would run in production. None of them
holds up this week's work. The options are compared in the
[spec](spec.md#vector-store-decision).

5. **How much growth do you expect?** Polaris holds about 120,000 policies
   today.
6. **How many searches a day, and how many at the busiest time**, such as the
   hours after a major storm?
7. **May policy text go to a third party** outside your AWS account, once names
   and addresses are removed? Who has to approve that?
8. **Do you already run Postgres or Aurora**, and could this use it? Which
   version, and which team looks after it?
9. **What is the budget**, both to set this up and to run it each month?
10. **How fresh must the index be?** When a policy is issued or amended, must it
    be searchable within minutes, by the next day, or later?
11. **How often might the AI model that powers search change?** Each change means
    processing every document again. Does a new model need your approval?

## Your answers

We add each answer here with its date. Answers to questions 1 and 3 change a
rule, so each also gets a short decision record.

- **Question 1, `JVM-CL-250902` (Dana, by email, 2026-12-15, 6:30 PM, settled
  with Tomás):** the coverage record keeps saying the limit wasn't migrated, and
  nothing fills it in. Where the policy document on file prints an amount, an
  answer may quote it exactly, labelled as coming from that document with a link
  to the passage, never as the recorded coverage or a coverage decision. An
  adjuster checks it before it is used on the claim or sent outside the company.
  Recorded in [ADR 0006](../adr/0006-document-amounts-on-unmigrated-claims.md)
  and built in [ticket 9](../tickets/week2-09-document-amounts.md).
