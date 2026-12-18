# Week 2 honest read: policy documents and retrieval

Written at the start of Week 2 (2026-12-14), before any retrieval code. It
covers what today's search actually does, what the policy documents hold, and
what would go wrong if we pointed a search at them naively. Background:
[Week 1 honest read](../week1/honest-read.md) and [Week 1 spec](../week1/spec.md).

How this was checked: throwaway scripts outside the repo read every file under
`fixtures/policy_documents/` and ran today's `KeywordEvidenceRetriever` against
a freshly seeded scratch database. No app code or local database was changed.
All data is fictional. Policyholder names and addresses are left out of this
page on purpose, even though every policy document contains them.

## Short answers

1. `training/evaluation/rag_cases.json` tests search over **claim evidence
   notes**, not policy documents. It never touches any of the 215 policy
   documents, and no code reads the file yet.
2. `JVM-CL-260014` (loss 2026-10-24) has two documents on file. The answer must
   come from **`JVM-DOC-HO-20481-2026`**, not the amended
   `JVM-DOC-HO-20481-2026-A1`, which took effect four days after the loss.
3. Caller-worded questions return evidence notes that match on accidents like
   "the" inside "sheathing" and "for" inside "before". The facts the caller is
   asking about are in the policy document, which the search can't see.
4. Not today: evidence search is scoped to one claim and tested. As soon as
   policy documents are searchable, yes, easily, unless results are filtered to
   the claim's own policy and term.
5. Yes to all four: one policy with no document, 22 with two terms, 11
   amendments (three dated in 2027), and one pre-migration claim whose
   "not migrated" limit sits in plain view in its policy document.

## 1. What `rag_cases.json` actually searches

**The file.** `training/evaluation/rag_cases.json` holds three cases on two
claims:

| Case | Claim | Question | Expects | Must not return |
| --- | --- | --- | --- | --- |
| rag-001 | `JVM-CL-260014` | What part of the detached structure needs repair? | `JVM-EV-260041` | `JVM-EV-260043` |
| rag-002 | `JVM-CL-260014` | When did the wind begin? | `JVM-EV-260042` | `JVM-EV-260043` |
| rag-003 | `JVM-CL-260015` | Was the insured vehicle moving? | `JVM-EV-260043` | `JVM-EV-260041`, `JVM-EV-260042` |

**What it searches.** Every expected answer is an evidence number
(`JVM-EV-...`). The search it describes is `KeywordEvidenceRetriever.search` in
`app/modernization/local_baseline.py`. It loads one claim through
`Repositories.get_claim` and scores that claim's evidence rows (title, category
and body) from SQLite. It is exposed at `GET /api/claims/{claim_number}/retrieval`
(`app/routes/api.py`) and is the "not AI" fallback for "Ask about this claim"
(`app/modernization/claim_question.py`). The whole searchable universe is the
six evidence notes seeded in `app/seed.py`: two on `JVM-CL-260014`, one on
`JVM-CL-260015`.

**Nothing runs it.** No script or test reads `rag_cases.json`. The nearest
thing is `tests/test_modernization_baseline.py`, which checks claim scoping and
pins the paraphrase miss (`"detached structure surface replacement"` returns
nothing).

**What it never touches.** All 215 policy documents: the 5 at the top of
`fixtures/policy_documents/` and the 210 in `fixtures/policy_documents/corpus/`.
That includes the two documents for `JVM-CL-260014`'s own policy. The README
says it plainly: "The app does not read them yet." So the evaluation set can't
tell us whether an answer came from the right policy, the right term or the
right version of a document, which is the whole Week 2 problem.

**What the three cases return today:**

- rag-001 returns `JVM-EV-260041` and `JVM-EV-260042` **tied** at 0.143.
  260041 matches only "repair" (from its title "Repair estimate"); 260042
  matches only "the". The tie is broken by evidence number, so it passes by
  alphabetical luck.
- rag-002 returns `JVM-EV-260042` at 0.4 on "wind" and "the". "begin" misses,
  because the note says "began".
- rag-003 returns `JVM-EV-260043` at 0.6 on "the", "vehicle" and "was". The
  note says "stationary"; the search never sees "moving". It finds the right
  note, but not because it understood the question.

## 2. `JVM-CL-260014`: which policy document applies

The claim (from `app/seed.py`): policy `JVM-HO-20481`, wind-thrown branch
opened the detached garage roof, **loss date 2026-10-24**, status
`UNDER_REVIEW`.

Documents on file for `JVM-HO-20481`:

| Document | Folder | Type | Issued | Takes effect | Cov. A | Cov. B | Deductible |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `JVM-DOC-HO-20481-2026` | `fixtures/policy_documents/` | Declarations and policy wording | 12/02/2025 | 01/01/2026 (term start) | $420,000 | $42,000 | $2,500 all perils |
| `JVM-DOC-HO-20481-2026-A1` | `fixtures/policy_documents/corpus/` | Amended declarations; "Replaces: JVM-DOC-HO-20481-2026" | 10/28/2026 | 10/28/2026 | $435,000 | $43,500 | $2,500 all perils |

**The answer should come from `JVM-DOC-HO-20481-2026`.** The amendment
("Coverage A increased after a kitchen addition, effective 10/28/2026") took
effect four days after the loss. Both share the policy term 01/01/2026 to
12/31/2026, so "is the loss date inside the term?" is not enough. The rule has
to be: the latest version whose own effective date is on or before the loss
date.

The claim's frozen coverage snapshot agrees with the original ($420,000 /
$42,000 / $2,500), because it was frozen at first notice on 10/24. Three things
could still pull the wrong document in:

- **"Newest wins" picks the amendment.** It replaces the original, it's newer,
  and it says so in its header.
- **Polaris already moved on.** `fixtures/polaris/extract_0043.psv` carries the
  amended limits (`DWEL=43500000`). Once applied, the policy row on the
  Policies page shows the A1 figures, not the ones in force on the loss date.
- **The two versions live in different folders.** A loader that reads only the
  top-level folder never sees amendments; one that reads both and keys on
  "latest" gets the wrong one.

Only the Coverage A to D limits and the premium differ between the two. The
wording an adjuster would look at for this loss is identical in both:
Coverage B names "a detached garage or shed"; the perils section says "Damage
caused by a tree, limb or branch thrown by wind is covered as windstorm"; the
declarations give roof year 2014; and the loss settlement condition treats roof
surfaces over 15 years old differently. (Whether any of that applies is the
adjuster's call, per ADR 0002.)

## 3. Three questions in a caller's words

Run against today's search on `JVM-CL-260014`. Scores are the share of
question words (three letters or more) found anywhere in the note, as
substrings.

**"A tree came down on my garage in the storm. Am I covered for that?"**

| Returned | Score | Matched on |
| --- | --- | --- |
| `JVM-EV-260042` Loss statement | 0.333 | "garage", "storm", "the" |
| `JVM-EV-260041` Repair estimate | 0.111 | "for", inside "be**for**e" |

Missing: the caller's real question is about coverage. The answer's material
is Coverage B ("a detached garage or shed") and the falling-branch sentence in
`JVM-DOC-HO-20481-2026`, Section I. The caller says "tree"; the note says
"branch"; the policy says "tree, limb or branch". Search can't reach the policy,
and "covered" appears in no evidence note.

**"How much do I have to pay myself before you pay anything?"**

| Returned | Score | Matched on |
| --- | --- | --- |
| `JVM-EV-260041` Repair estimate | 0.125 | "before" (from "before deductible review") |

Missing: the caller means the deductible but never says "deductible". The
$2,500 all-perils figure is in the coverage snapshot and in both policy
documents. The AI path gets the snapshot (through `app/legacy/coverage.py`), so
the model can answer this; the keyword fallback cannot, and shows a repair
estimate with a dollar figure that isn't the answer.

**"My roof is getting old. Will you pay for a brand new one?"**

| Returned | Score | Matched on |
| --- | --- | --- |
| `JVM-EV-260041` Repair estimate | 0.2 | "roof" inside "roofing", "for" inside "before" |
| `JVM-EV-260042` Loss statement | 0.1 | "roof" |

Missing: the roof year (2014) on the declarations page and the loss settlement
condition ("replacement cost" vs. "actual cash value" for roofs over 15 years
old). "Brand new" and "old" share no words with "replacement cost" or "actual
cash value". Neither fact is in any evidence note.

**What this shows about the search itself:**

- **Substring matching makes false friends.** "the" matches "sheathing", "for"
  matches "before", "new" matches "renewal", "pay" matches "nonpayment". In the
  policy documents, "tree" matches a named insured's surname.
- **Filler words count.** "the", "for", "you", "that" are scored like real
  words, and a long question dilutes every score.
- **Every hit is an evidence note.** All three questions are about the policy,
  and the policy is not in the index.

**If the same rule were pointed at all 215 documents** (a scratch experiment,
not app behaviour): the garage question gives 18 documents tied at the top
score, and `JVM-DOC-HO-20481-2026` ranks 21st. For the deductible question, the
top 51 results are all **auto** policies (they say "deductible" in the
coverage table and "pay" throughout), and the claim's own policy ranks 54th.

## 4. Could one claim's search return another policy's documents?

**Today, no.** `KeywordEvidenceRetriever.search` loads only the named claim and
loops over that claim's evidence. `test_keyword_retrieval_is_claim_scoped` in
`tests/test_modernization_baseline.py` checks that `JVM-EV-260043` (an auto
claim) never comes back for `JVM-CL-260014`, and rag-003 checks the reverse.

**Once policy documents are searchable, yes, unless we prevent it.** The
experiment in section 3 returned other customers' policies first every time.
The reasons are structural:

- **182 policies share near-identical wording.** All 164 homeowners documents
  use the same template; only the declarations differ. Any wording question
  ties across dozens of documents, so ranking alone can't keep results on the
  right policy.
- **Filter by the declarations' "Policy number", not the file path.** A
  policy's base document and its amendment sit in different folders. File
  names happen to match the policy number in all 215 files today, but that is
  a convention, not a guarantee.
- **Filter by term and effective date too.** Same policy, wrong term or wrong
  amendment is still a wrong answer (section 2), and the wording changed
  between form editions (section 5).
- **Two claims share a policy.** `JVM-CL-250902` and `JVM-CL-260016` are both on
  `JVM-HO-19307`. Sharing that policy's documents between them is correct;
  evidence must still stay claim-scoped.
- **Every document opens with the named insured and the property address.**
  If declarations are chunked and sent to the model, they carry exactly what
  CLAUDE.md says must never reach a model or a log. Policy text needs the same
  redaction as evidence text before it goes anywhere.

No named insured or address appears on more than one policy in this sample, so
a name-based mix-up isn't in the data today. We still shouldn't look anything
up by name.

## 5. Gaps, multiple terms, amendments and migration signs

The documents cover 182 policies (131 homeowners, 51 auto) out of about
120,000 in Polaris. Every one of the 215 has a complete declarations block:
no blank limits, no `0` placeholders, no migration stamps.

**No document**

- `JVM-HO-22118`: appears only in `fixtures/polaris/extract_0043.psv`, on the
  row quarantined for its month-13 date. No document on file.
- Every other policy in the seed or the Polaris extracts has one:
  `JVM-HO-20481`, `JVM-PA-18732`, `JVM-HO-19307`, `JVM-HO-17254` and
  `JVM-PA-21040`. `JVM-PA-21040` has a document but isn't in the seeded
  database until extract 43 is applied.

**Several terms (22 policies, two consecutive annual terms each)**

`JVM-HO-30682`, `-31264`, `-31971`, `-32371`, `-32493`, `-35022`, `-38963`,
`-38987`, `-44045`, `-45894`, `-49515`, `-50055`, `-50138`, `-50553`, `-57066`,
`-59730`, `-61758`, `-65382`, `-66946`, `-67023`, `-69279`, `-69583`. The later
term is labelled "Renewal declarations and policy wording".

The terms differ in wording as well as numbers. Twelve 2023 terms and
`JVM-DOC-HO-17254-2024` use form edition **JV-HO 3 (07/19)**; every other
document uses **(01/24)**. Comparing `JVM-DOC-HO-30682-2023` with
`JVM-DOC-HO-30682-2024`, the newer edition changes:

- **Seepage exclusion:** "weeks, months or years" becomes "14 days or more".
- **Notice:** "as soon as reasonably possible" becomes "within 60 days".
- **Roofs:** always replacement cost becomes actual cash value over 15 years
  old.
- **Matching:** "we do not pay to replace undamaged material to match" becomes
  "we pay to replace the undamaged material on that elevation".
- **Suit deadline:** one year becomes two.

Retrieving the wrong term doesn't just give a stale limit; it can give the
opposite rule.

**Amendments (11)**

| Amendment | Effective | Change |
| --- | --- | --- |
| `JVM-DOC-HO-20481-2026-A1` | 10/28/2026 | Coverage A raised |
| `JVM-DOC-HO-34968-2026-A1` | 06/17/2026 | Deductible lowered |
| `JVM-DOC-HO-36699-2026-A1` | **05/05/2027** | Deductible raised |
| `JVM-DOC-HO-37112-2026-A1` | 07/31/2026 | Deductible lowered |
| `JVM-DOC-HO-42699-2026-A1` | 11/19/2026 | Coverage A raised |
| `JVM-DOC-HO-49333-2026-A1` | 10/06/2026 | Water backup endorsement added |
| `JVM-DOC-HO-54059-2026-A1` | **05/24/2027** | Coverage A raised |
| `JVM-DOC-HO-57058-2026-A1` | **03/11/2027** | Deductible raised |
| `JVM-DOC-HO-59508-2026-A1` | 07/15/2026 | Water backup limit raised |
| `JVM-DOC-HO-61060-2026-A1` | 06/24/2026 | Coverage A raised |
| `JVM-DOC-HO-61247-2026-A1` | 05/31/2026 | Water backup endorsement added |

- **Three are dated in the future.** Their "Declarations issued" dates are
  2027, after today. They might be scheduled changes or bad dates. Either way,
  a "newest document wins" rule would apply them to a loss that happens today.
- **Premiums don't track coverage.** In four amendments Coverage A goes up and
  the premium goes down (for example `JVM-HO-20481`: $1,560 to $1,420). We
  shouldn't use the premium as a signal for anything.

**Signs of not having been migrated**

- **The documents hold what the claim record lost.** `JVM-CL-250902` (loss
  2025-12-08) has a generation-1 snapshot with dwelling limit and deductible
  `0`, which means "not migrated, check Polaris". But `JVM-DOC-HO-19307-2025`,
  whose term (11/20/2025 to 11/19/2026) covers that loss date, states a
  dwelling limit and a deductible. CLAUDE.md says never to quote a dwelling
  limit for this claim. A policy-document retriever would put a figure from
  this document straight in front of the model. This page deliberately doesn't
  repeat it.
- **The document store lags Polaris.** Extract 43 cancels `JVM-HO-19307`, but
  there is no cancellation or amended declarations document for it.
- **`JVM-HO-22118` has no document** (see above).
- **Older form editions:** the 13 documents on JV-HO 3 (07/19) predate the
  January 2026 migration. Their wording is intact, but it isn't the current
  form, and nothing in the claim record says which edition applied.

## Questions for Dana before we build

1. **`JVM-CL-250902`:** does the policy document count as the "archived Polaris
   form" for the missing limit, or does the rule stand? Until you decide, we'd
   keep coverage figures coming only from `app/legacy/coverage.py`, and strip
   limits and deductibles from retrieved policy text for any claim whose
   snapshot is not migrated.
2. **The 2027 amendments:** are these scheduled changes or bad dates? Who can
   confirm with the document store?
3. **Which comes first when they disagree,** the policy document or the Polaris
   extract? For `JVM-HO-20481` they agree; for `JVM-HO-19307`, Polaris says
   cancelled and the documents don't.
4. **Evaluation:** can an adjuster write five to ten caller-worded questions
   per policy type, with the expected document, section and version? Today's
   `rag_cases.json` can't measure any of this.
