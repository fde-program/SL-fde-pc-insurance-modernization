# 6. Prove a search can never return another policy's documents

Part of the [Week 2 spec](../week2/spec.md). Background:
[Week 2 honest read](../week2/honest-read.md), section 4. Lands with
[ticket 2](week2-02-document-for-claim.md), before any search uses documents.

**Story.** As Dana, I need to know that an answer about one policyholder's
claim can never show another policyholder's policy, however the question is
worded.

**Ticket.** Add tests that would fail if any search path returned a passage
from a policy other than the claim's. The filter must pick the candidates
before ranking, not trim the ranked results afterwards, so a strong match on
another policy can never squeeze in.

Cover every path: the embedding search, the local fallback, the
`/api/claims/{claim_number}/retrieval` endpoint and the "Ask about this
claim" fallback view.

**Done when** tests show:

- For each seeded claim, a set of questions returns only passages whose
  policy number matches the claim's. The questions include wording shared by
  all 164 homeowners documents, a question naming another policy number
  ("What's the deductible on JVM-HO-34968?"), and a question naming another
  policy's insured.
- For each of the 182 policies in the sample, a synthetic claim on that policy
  with a generic question gets only its own policy's passages (both search
  modes; the embedding mode with a fake that ranks another policy highest).
- A document whose file name says one policy but whose declarations say
  another is filed under the declarations' policy (ticket 1) and stays out of
  the other policy's results.
- Claims on the same policy (`JVM-CL-250902` and `JVM-CL-260016`) may share
  that policy's passages, but neither ever returns the other's evidence notes.
- The test runs in the normal suite with no key.
