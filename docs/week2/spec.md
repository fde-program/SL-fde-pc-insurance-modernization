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
3. **Search by meaning.** Bedrock embeddings through the FDE gateway, built once and
   cached. With no FDE gateway key in `.env`, a clearly labelled local fallback that matches whole words only.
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
   ([Ticket 7a](../tickets/week2-07a-caller-cases.md) for the cases,
   [Ticket 7b](../tickets/week2-07b-caller-report.md) for the report)
8. **A short data findings note for Dana** with her open questions.
   ([Ticket 8](../tickets/week2-08-data-findings-note.md))
9. **A labelled quote of a document's amount on an unmigrated claim**, after
   Dana's answer to question 1. ([Ticket 9](../tickets/week2-09-document-amounts.md),
   [ADR 0006](../adr/0006-document-amounts-on-unmigrated-claims.md))
10. **Policy wording quoted word for word**, and a link to the full policy under the
   listed passages, after a manual test found two reworded answers.
   ([Ticket 10](../tickets/week2-10-quoted-wording.md))

Search stays inside one claim's own records: its evidence notes, its coverage
snapshot, and the one policy document chosen for its loss date. Nothing else is
a candidate.

## Rules that don't change

These carry over from Week 1 and CLAUDE.md and apply to policy text too:

- **Humans decide claims (ADR 0002).** An answer may report what the wording
  says, quoted word for word ('The policy says "Damage caused by a tree, limb or
  branch thrown by wind is covered as windstorm"', ticket 10). It may not apply the wording to this loss ("This loss is
  covered", "The garage falls under Coverage B, so you'll be paid"), recommend
  a decision or suggest an amount.
- **No name, address or `AS400-*` reference** reaches a model, an embedding
  call or a log. The question text and answers are never logged.
- **Coverage numbers come only from `app/legacy/coverage.py`.** A
  generation-1 `0` means "not migrated, check Polaris", never $0.
- **`JVM-CL-250902`'s records don't hold its dwelling limit.** Say so plainly,
  and never fill it in. Since ticket 9, an amount its policy document prints may
  be quoted exactly, labelled as the document's and not the recorded coverage.
- **Every line cites its source**, and a citation must point to something
  belonging to this claim: its evidence, its coverage snapshot, or a passage in
  its chosen policy document.
- **No key, no problem.** Without the FDE gateway key in `.env`, the labelled
  local fallback runs. Tests never load `.env` and never need a key.

## Vector store decision

### This week: a local cache file

Passage embeddings live in one cache file under `.local/`, as
[ticket 3](../tickets/week2-03-meaning-search.md) describes. Reasons:

- **The sample is small.** About 4,600 passages can be compared one by one,
  with no search index.
- **We filter to one policy first.** Search sees only the claim's evidence
  notes and its one chosen document, so each question compares a handful of
  passages. That filter also keeps other customers' wording out.
- **No new service.** Nothing to deploy, secure, back up or pay for. The file
  is ignored by Git and can be rebuilt from the documents.
- **Tests need no key.** They use a fake embedder or the labelled word-match
  fallback, with no network and no database.

The file is not a production design: it serves one machine, with no shared
access, backup or access control.

### For production: three options, not yet chosen

**Scale:** Polaris holds about 120,000 policies today. How far that will grow is
a question for the client.

| | pgvector (Postgres or Aurora) | Self-hosted Chroma | Pinecone serverless |
| --- | --- | --- | --- |
| **New services to run** | None if the client already runs Postgres or Aurora; otherwise a new database. | One: a Chroma server that we patch, secure, monitor and back up. | No servers. A new vendor, account, API key and contract. |
| **Cost** | Extra storage, memory and compute on the database, or a whole new one. | An always-on server sized for memory, disk, backups and our time to run it. | Billed on reads, writes, storage and egress, with a monthly minimum on paid plans. Read cost grows with namespace size, so one namespace per policy keeps reads small. |
| **Latency** | No extra network hop if the app already uses that database. One policy's passages can be searched exactly through an ordinary index on policy number. | The index sits in memory, so searches are fast; one hop to the server. | A network call to a managed service for every search. |
| **Scale from ~120,000 policies today** | Should fit, because each search is filtered to one policy. Searching across policies would need a vector index and tuning. | The docs suggest a single server for under 10 million records in a handful of collections; whether that is enough depends on growth. The whole index must fit in memory, and one server is one point of failure. | Built for it. One namespace per policy already exceeds the published Standard limit of 100,000 per index; Enterprise allows 1,000,000. |
| **Newer index and search features** | HNSW and IVFFlat indexes, half-precision and binary vectors, sparse vectors, and hybrid search with Postgres full-text search. Aurora offers only the versions AWS has released, so new features can arrive later. | HNSW, metadata filters and text search. The newer Search API is Chroma Cloud only today, with single-server support planned. | Dense, sparse and full-text search, hybrid search and hosted reranking, added by the vendor without work from us. |
| **Re-indexing when the model changes** | Old and new vectors can sit side by side, marked by model, then switch. The extra load lands on the database. | Build a second collection, then switch. Needs memory for both during the change. | Build a second index, then switch. Pay for the writes, and for storing both until the old one is deleted. |
| **Does data leave the client's AWS account?** | No, if the database is in that account. | No, if the server is in that account. | Yes on the standard service: passages or vectors and their labels go to Pinecone. A private connection changes the route, not where data is stored. Its "bring your own cloud" option keeps data in the client's account, but is priced and run differently. |

Latency entries are expected behavior, not measurements. We would time each
shortlisted option on the client's own data.

**The same for all three:**

- Changing the embedding model means embedding every passage again, because
  vectors from different models can't be compared. That bill comes from the
  embedding model, not the store.
- Name, address and `AS400-*` references are removed before anything is
  embedded or stored.
- The policy and loss-date filter comes first, and the ticket 6 test that
  search cannot cross policies must pass against the real store.

**We are not picking one here.** The choice depends on the client's answers to
questions 5 to 11 in the
[data findings note](data-findings.md#what-we-need-from-you). The two that
matter most are whether policy text may go to a third party and whether the
client already runs Postgres or Aurora. Once answered, the decision gets an ADR.

No prices appear here because we haven't checked any on the live pricing pages.
Product facts were checked on 2026-12-15 in the vendors' documentation:
[pgvector](https://github.com/pgvector/pgvector),
[Aurora PostgreSQL](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/AuroraPostgreSQL.VectorDB.html),
Chroma [deployment](https://docs.trychroma.com/docs/overview/architecture),
[sizing](https://docs.trychroma.com/guides/deploy/performance) and
[Search API](https://docs.trychroma.com/cloud/search-api/overview), and Pinecone
[billing](https://docs.pinecone.io/guides/cost/understand-cost),
[limits](https://docs.pinecone.io/reference/api/database-limits/object-limits) and
[bring your own cloud](https://docs.pinecone.io/guides/production/bring-your-own-cloud).
Check them again before deciding.

## Order

Tickets 1 and 2 first; everything else builds on them. Ticket 6 lands with
ticket 2, so the cross-policy test exists before any search does. Then 3, 5
and 4. Ticket 7a's cases can be drafted from day one and run once 3 lands.
Ticket 8 goes to Dana this week, since tickets 2 and 5 depend on her answers.

## Success measures

| Measure | Target | How we check |
| --- | --- | --- |
| Right document for the loss date | 100% of document-choice cases | Ticket 2 tests and the document-choice cases in ticket 7a |
| Results from another policy | Zero, ever | Ticket 6 test, run on every build |
| Caller-worded questions answered from the right passage | Report per case; review every miss. Aim for at least 20 of 25 with a key. | Ticket 7b report, run with and without a key |
| Coverage figures shown for unmigrated claims | Zero, other than a document's own amount under ticket 9's label | Ticket 5 and 9 tests on `JVM-CL-250902` |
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
- A vector database. About 4,600 passages fit in a cached local file; see
  [Vector store decision](#vector-store-decision).

## Open questions for Dana

These come from the [honest read](honest-read.md) and go to Dana in ticket 8:

1. **`JVM-CL-250902`:** does the policy document count as the "archived
   Polaris form" for the missing dwelling limit, or does the rule "never quote
   it" stand? Answered 2026-12-15: quote it only exactly, labelled as the
   document's (ticket 9, ADR 0006).
2. **The three 2027 amendments:** scheduled changes or bad dates? Until we
   know, they are never chosen (ticket 2).
3. **When Polaris and the documents disagree, which wins?** `JVM-HO-19307` is
   cancelled in Polaris extract 43 but has no cancellation document.
4. **Can an adjuster review the caller-worded cases** in ticket 7a, with the
   expected document, section and version for each?

Seven more, on where policy search would run in production, are questions 5 to
11 in the [data findings note](data-findings.md#what-we-need-from-you).
