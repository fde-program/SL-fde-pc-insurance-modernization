# 2. Pick the right policy document for a claim

Part of the [Week 2 spec](../week2/spec.md). Background:
[Week 2 honest read](../week2/honest-read.md), sections 2 and 5. Depends on
[ticket 1](week2-01-policy-passages.md).

**Story.** As an adjuster, I want answers to come from the policy as it stood
on the day of the loss, so I'm not reading a limit or a rule that came in after
the loss, or one from last year's policy.

**Ticket.** Given a claim, choose exactly one document:

1. Same policy number as the claim (from the declarations, ticket 1).
2. The loss date falls inside the document's policy term.
3. The document's effective date is on or before the loss date.
4. Of those, the latest version, following the "Replaces" chain. Never pick by
   file name, folder, issued date alone or "newest wins".
5. Never pick a document issued after today. The three 2027 amendments
   (`JVM-DOC-HO-36699-2026-A1`, `JVM-DOC-HO-54059-2026-A1`,
   `JVM-DOC-HO-57058-2026-A1`) are never chosen until Dana answers open
   question 2.

If no document qualifies, the claim gets none, and answers say plainly: "No
policy document on file covers this claim's loss date." Policy wording is then
never taken from another term or version as a stand-in.

Search (ticket 3) runs only over the chosen document's passages. The choice
is shown on the claim page: document ID, term and effective date.

**Done when** tests show:

- `JVM-CL-260014` (loss 2026-10-24) gets `JVM-DOC-HO-20481-2026`, not the
  amendment effective 2026-10-28.
- The same policy with a loss on 2026-10-28 or later gets
  `JVM-DOC-HO-20481-2026-A1`.
- `JVM-CL-250871` gets `JVM-DOC-HO-17254-2024`, `JVM-CL-250902` and
  `JVM-CL-260016` get `JVM-DOC-HO-19307-2025`, and `JVM-CL-260015` gets
  `JVM-DOC-PA-18732-2026`.
- A loss on `JVM-HO-30682` in its 2023 term gets the 2023 document, not the
  2024 renewal (they differ in edition and wording).
- A loss on `JVM-HO-36699` dated today gets the base document, never the 2027
  amendment.
- A loss outside every term on file, and a policy with no documents
  (`JVM-HO-22118`), get "no document" and no wording.
- The claim page shows which document was used.
