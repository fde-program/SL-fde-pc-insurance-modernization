# 3. Search that understands meaning, not just matching words

Part of the [Week 2 spec](../week2/spec.md). Background:
[Week 2 honest read](../week2/honest-read.md), section 3. Depends on
[tickets 1](week2-01-policy-passages.md) and [2](week2-02-document-for-claim.md).

**Story.** As a service rep on the phone, I want to type the caller's own
words ("a tree came down on my garage", "how much do I pay myself") and get the
right part of the policy, even though the policy says "Coverage B" and
"deductible".

**Ticket.** Replace keyword overlap with embedding search over the claim's
evidence notes and the passages of its chosen document.

- **Model:** a Bedrock text embedding model (proposed: Titan Text Embeddings
  V2). Confirm the model ID, region and price on the live pricing page, and
  record them with the check date next to the constants, like Week 1's
  Nova Lite prices.
- **Access:** the FDE gateway key in `.env`, through the same gateway as the
  claim summary (`app/modernization/bedrock.py`).
- **Built once, cached.** Passage embeddings are stored in a local cache file
  under `.local/`, keyed by passage text fingerprint, model ID and prompt
  version. Only new or changed passages are embedded. The cache is never
  committed.
- **Per question:** one embedding call on the redacted question, with the same
  timeout and fallback reasons as Week 1 (`no_key`, `timeout`, `http_error`).
- **Local fallback, clearly labelled.** With no FDE gateway key in `.env`, an
  error or a timeout, search uses whole-word matching with common words ignored
  (`the`, `for`, `you`), never word fragments. A simple plural
  counts as the same word ("deductible" matches "Deductibles"). Results show the banner "Meaning-based search
  unavailable. Showing word matches (not AI)."
- **Logs:** one line per question with claim number, search mode, cost and
  reason code. No question text, no passage text.

**Done when**

- The search is added to `SEARCH_MODES` in `tests/test_no_cross_policy.py` (once
  with a fake embedder, once for the local fallback) and passes every test there.
- The three caller-worded questions from the honest read return the
  passage we expect in the top 3 with the FDE gateway key in `.env`: Coverage B
  and the falling-branch wording; the deductible; roof year and loss settlement.
- With no FDE gateway key in `.env`, the fallback runs and shows its banner.
  Tests pass without a key and never load `.env`.
- Fallback tests prove fragments don't match: "the" doesn't match
  "sheathing", "for" doesn't match "before", "new" doesn't match "renewal".
- A second start with an unchanged corpus makes zero embedding calls (counting
  fake); changing one passage re-embeds only that passage.
- The text sent to the embedding call has no name, address or `AS400-*`
  reference (test on a question that contains them).
- The model ID, region, price and check date are recorded next to the
  constants.
