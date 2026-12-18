# 4. Every answer cites the exact document and passage

Part of the [Week 2 spec](../week2/spec.md). Depends on
[tickets 2](week2-02-document-for-claim.md) and [3](week2-03-meaning-search.md).

**Story.** As an adjuster, when an answer says what the policy says, I want
one click to the exact passage it came from, so I can read the wording myself
before I rely on it.

**Ticket.** Extend the Week 1 citation rules to policy passages.

- A line that uses policy wording cites the document ID and passage ID, for
  example `JVM-DOC-HO-20481-2026` "Section I: Conditions".
- A cited passage must belong to the document chosen for this claim
  (ticket 2). A line citing any other document, version or passage is dropped,
  as Week 1 drops lines citing another claim's evidence.
- The link opens a read-only page for that document, scrolled to and
  highlighting the passage. The page shows the same redacted passage text the
  model saw, plus the document ID, term, effective date and form edition. It
  needs the "Read policy and claim" permission, checked on the server.
- Answer lines report what the wording says. A line that applies it to this
  loss ("this loss is covered", "this is excluded", "the garage qualifies")
  rejects the whole answer, like a recommendation does today (ADR 0002).
- The keyword fallback view links its passages the same way.

**Done when**

- Every shown line on `JVM-CL-260014` that mentions policy wording carries a
  passage citation, and following the link lands on that passage (page test).
- A model answer citing `JVM-DOC-HO-20481-2026-A1`, or another policy's
  document, for `JVM-CL-260014` loses that line (test with a fake gateway).
- "The policy says damage from a branch thrown by wind is covered as
  windstorm" is shown; "This loss is covered under Coverage B" rejects the
  answer (tests).
- The passage page is refused without the permission, when called directly.
- The passage page shows no name or address.
