# 1. Load the policy documents into passages

Part of the [Week 2 spec](../week2/spec.md). Background:
[Week 2 honest read](../week2/honest-read.md), sections 1 and 4.

**Story.** As an adjuster, I want the policy wording for my claim available to
"Ask about this claim", so I don't have to open the policy and hunt for the
right section myself. As Dana, I want no policyholder's name or address to
leave our systems on the way.

**Ticket.** Read every `JVM-DOC-*.md` file under `fixtures/policy_documents/`,
both the top folder and `corpus/`, and split each into passages at its `##` and
`###` headings. The coverage, deductible and conditions sections list separate
rules, so each bullet or table row there is a passage of its own, with the
section's label line and heading. Each passage keeps:

- document ID and policy number, both read from the document header and
  declarations, never from the file name or folder;
- section heading (for example "Section I: Conditions") and a stable passage
  ID that the citation link can use;
- policy term start and end, the document's effective date (term start for a
  base or renewal document, the "effective" date in "Reason for this version"
  for an amendment), its issued date, what it replaces, and its form edition.

Remove the named insured, residence premises and garaging address rows when
the passage is made, and mask any other appearance of the name, any whole-word
part of it, or the address, using the same rules as `redact` in
`app/modernization/claim_summary.py`. Removed text never enters the passage,
the cache or a log.

A document whose header can't be read (missing policy number, unreadable
effective date, an amendment that names no document it replaces) is refused
with a clear error naming the file, not loaded with a guess.

**Done when**

- All 215 documents load. The passage count per document and per section is
  printed by a small command, and the loader is covered by tests.
- `JVM-DOC-HO-20481-2026-A1` shows effective date 2026-10-28 and "replaces
  `JVM-DOC-HO-20481-2026`"; the base document shows 2026-01-01.
- A test scans every passage from all 215 documents and finds no named insured,
  no part of one, and no address. One case covers a surname that contains a
  common word (the honest read found one containing "tree").
- A test with a document whose file name disagrees with its declarations loads
  it under the declarations' policy number.
- A test with a broken header gets a refusal naming the file.
- No log line written while loading contains document text.
