# Roles, authority, and local security

## Role matrix

| Capability | Service representative | Adjuster | Evidence reviewer | Technical lead |
| --- | --- | --- | --- | --- |
| Read policy and claim | Yes | Yes | Yes | Yes |
| Record first notice | Yes | No | No | No |
| Append evidence | Yes | Yes | Yes | No |
| Verify or reject evidence | No | No | Yes | No |
| Change claim state | No | Yes | No | No |
| Approve or deny claim | No | Yes | No | No |
| Read system evidence | No | No | No | Yes |

The UI hides unavailable controls, but `app/auth.py` performs the decisive server check. Tests call forbidden endpoints directly to prove hidden controls are not the security boundary.

## Claim summary and the model

Every role that can read a claim sees its three-part summary: what the evidence says, coverage and limits, and what is missing or unclear. Open question for Dana: the brief describes a supervisor, but the app has no supervisor role, and none was added.

- **What a model receives:** the claim number, loss type, incident date, status, reported account, and each evidence note's number, status, category, title and text. The policyholder's name and address, the claim location, the legacy case reference and the decision reason are never sent. Any `AS400-*` reference, the full name, any whole-word part of the name of three letters or more ("Avery", "Ms. Holloway"; initials and one- or two-letter parts are left alone) or the address inside free text is masked before sending, and leading migration tags are stripped.
- **What is shown:** a model line is kept only if it cites exactly one evidence number on this claim. Coverage lines are built from `app/legacy/coverage.py`, never by a model, and an unmigrated generation-1 limit reads as a records gap with no number. Every line links to its evidence note, the coverage snapshot, or the evidence register.
- **Human authority (ADR 0002):** an answer that recommends approving, denying or paying, or that breaks a decision or figure rule below, is rejected whole and the labeled basic summary is shown. The summary cannot submit any form.
- **Decision rule (shared with Ask about this claim, `plain_status_line` in `app/modernization/claim_summary.py`):** decision wording is default-deny. Any line with a decision or payment word (approve, approval, deny, denial, decline, pay, payment, payout, settle, settlement, reimburse, compensate, eligible, grounds, merits, valid, legitimate, uphold, overturn, appeal and similar) rejects the whole answer, with two exceptions:
  - a plain statement of this claim's own recorded status, which must match it: "This claim was denied", "The claim status is denied" or "This claim was denied on 2026-01-04" on a denied claim, but never "This claim was approved" on a claim still under review. The line may not add a reason, a guess or a verdict ("because", "for", "could", "rightly", "correct", "supports").
  - a line saying the records do not show something: "The records do not show a payment for this claim", "There is no record of an approval or denial yet".

  Grant, accept and reject count as decision words when the claim itself is granted, accepted or rejected ("The claim was rejected"); "The note was rejected in review" is about evidence and stays allowed.
- **No directives:** a shown line may not tell a person or the claim what should, must or ought to happen ("The adjuster should grant this claim", "This claim should move forward"). Saying a record must be checked, verified or confirmed stays allowed ("The dwelling limit must be checked in the archived Polaris form"). Uncited lines are dropped unseen, so this rule applies only to the lines shown.

  So "The evidence supports approval", "The claim merits approval", "There are grounds to deny", "The claim appears valid", "The denial was correct" and "The evidence supports the denial" are all rejected. Statuses without a decision word, such as "The claim is under review", need no exception.
- **Figure rules (shared with Ask about this claim, `check_figures` in `app/modernization/claim_summary.py`):**
  1. Every figure in a line, with or without `$` or "dollars", in digits, with a `k`/"thousand" suffix or spelled out ("four thousand eight hundred"), and every clock time, must be held by a source the line cites or by the claim facts the model was given. Dates are not figures and stay allowed; spelled-out counts of one to twelve ("two notes") are not figures unless a currency word follows.
  2. Money is default-deny. A number counts as money unless a measurement or count follows it ("180 square feet", "50%"); dates and clock times never do. A money figure is shown only when the line reports what its source says (estimate, quote, invoice, receipt, listed, total), or reports a limit or deductible while citing `[COVERAGE]`. Even then it is rejected beside a judgement (reasonable, fair, worth, appropriate, adequate, in line with and similar) or wording that offers it as a recommended, suggested, claim, settlement or payout amount, or as something to pay, give or offer.
  3. On a claim with an unmigrated limit or deductible (such as JVM-CL-250902), any figure in a line with a coverage or insured-value word (limit, deductible, cover, insured, dwelling, policy, worth, value) is rejected, however it is worded and whatever it cites. So is any money figure in a line citing a policy document, and any line saying coverage is absent or the loss is not covered ("There is no dwelling coverage", "The loss is not covered"). Saying the records do not hold the figure ("The records do not hold the dwelling limit for this claim") is allowed.
  These are pattern rules, not understanding: they fail to the labeled non-AI view, and a person still reads the evidence before deciding.
- **Logs:** one line per summary with the claim number, model, cost, whether the fallback was used, and a short reason code such as `timeout` or `uncited`. Nothing else, including error messages and model text, is logged.

## Ask about this claim

Every role that can read a claim can ask one question of up to 300 characters in the box under the summary (`app/modernization/claim_question.py`).

- **Form:** a POST protected by the actor-bound CSRF token like every other form and checked for `view_claim` on the server. The answer is rendered on the page itself, not via a redirect, so the question never appears in a URL or the access log. Nothing is written to the database or the audit log, because nothing changes.
- **What a model receives:** the same redacted claim text as the summary, the coverage snapshot as worded by `app/legacy/coverage.py` (an unmigrated limit reads as "not migrated", with no number), the closest passages of the one policy document chosen for the loss date (already without name and address, and with every dollar amount masked), a list of the sources it may cite, and the question, redacted the same way.
- **What is shown:** each line must cite at least one source, an evidence number on this claim, `[COVERAGE]` for the coverage snapshot, or a policy passage such as `[JVM-DOC-HO-20481-2026#section-i-exclusions]`. Because a question often draws on several notes, a line may cite more than one, anywhere in the line. A line that cites or names a note not on this claim is dropped. The summary's checks apply: any recommendation to approve, deny or pay, or any break of the figure rules above, rejects the whole answer. A figure counts as held when any one of the line's cited sources holds it, so "The dwelling limit is $420,000 [COVERAGE]" is shown on a migrated claim. So is "The house is insured for $420,000 [COVERAGE]", but only when the snapshot is all the line cites, holds that figure, and the line doesn't speak of the loss, claim, damage or repairs.
- **Policy wording (`app/modernization/policy_wording.py`):**
  - A line that uses policy wording must cite a passage the model was given for this question. A line citing another document, version or passage is dropped. The citation opens that passage on the document page below.
  - A line may report the wording, never apply it to this loss. "The policy says damage from a branch thrown by wind is covered as windstorm" is shown. "This loss is covered under Coverage B" or "The garage qualifies" rejects the whole answer, cited or not.
  - A report opens with the policy as its subject, points at nothing on this claim, draws no conclusion, and names "the roof" or "the garage" only as the cited passage does. Inside a report, the policy's own words such as "settled" or "must give notice" are allowed when the passage holds them.
  - A bare duty or deadline that cites only policy passages ("You must give notice within 60 days") is shown as "The policy says: You must give notice within 60 days" and held to the same rules. A line with a coverage verdict or a decision word is never given that opening.
  - On an unmigrated claim, such a report may also give the policy's time limits ("14 days") and say that a cause is not covered, if the cited passage rules causes out. It may not speak of the dwelling, coverage, limits or deductibles being absent, and no other figure is allowed.
  - A passage never backs a money figure. Limits and deductibles come only from the coverage snapshot.
  - These are pattern rules too. They can't tell whether a report is accurate, which is why every one links to the wording.
- **Document page (`/claims/{claim}/documents/{document}`):** read-only, and needs "Read policy and claim" (both `view_policy` and `view_claim`), checked on the server. It shows the document ID, term, effective date, form edition and the same redacted passages the search uses. The model gets them with dollar amounts masked as well. It opens only the document chosen for that claim. On an unmigrated claim it leaves out and masks the same figures as the search does, which is why the page belongs to a claim and not to the document alone.
- **Fallback:** with no key, an error, a timeout or a rejected answer, the page shows "AI answer unavailable. Showing the closest records (not AI answers)." and what the search below found. Evidence excerpts are the same text the evidence register shows on the page, minus the leading migration tag. On a claim with an unmigrated limit or deductible, the page also says which ones the records do not hold, citing the coverage snapshot, whatever the question was. It says so under an AI answer too, unless the answer already does.
- **Search:** every question also searches this claim's evidence notes and the passages of the one policy document chosen for its loss date (`app/modernization/claim_search.py`). Those are picked before anything is ranked, and `tests/test_no_cross_policy.py` holds every search to it. The question, notes and passages are redacted before they go to the embedding model. Vectors are cached in `.local/embeddings.db`, keyed by a fingerprint of the text; the text itself is not stored. With no key, an error or a timeout, whole words are matched and the page says "Meaning-based search unavailable. Showing word matches (not AI)." The search runs before the model, which is given the passages found; they are also listed under its answer. Every listed passage links to the document page.
- **Unmigrated coverage:** the document's limit and deductible sections and any endorsement schedule line holding an amount are left out of the search, and any other amount or percentage in its wording is masked, so a figure the claim records don't hold is neither embedded nor shown. The rule follows the claim's own snapshot, not its policy: `JVM-CL-260016` is on the same policy as `JVM-CL-250902` and is not restricted (`tests/test_unmigrated_coverage.py`).
- **Logs:** one line per question on `app.claim_question` with the claim number, model, cost, whether the fallback was used, and a short reason code (`docs/operations.md`), and one on `app.claim_search` with the claim number, search mode, cost and reason code. The question, the answer and the text found are never logged.
- **The key:** `FDE_GATEWAY_KEY` lives in the git-ignored `.env`, which only `run.py` and `scripts/embed_claims.py` load. It is read from the environment at call time, sent only as the `Authorization` header to the FDE gateway over verified HTTPS (redirects are refused), and never stored in settings, logged, put in an error message, committed, or pasted into chat.

## Local session model

The role switcher sets an HTTP-only, same-site cookie containing one committed actor ID. It is a local development convenience, not authentication. It is safe only for the loopback local application with fixture data. A production system would require real identity, session rotation, revocation, and organizational role mapping.

Mutation forms include an HMAC CSRF token bound to the actor ID. Responses include a same-origin Content Security Policy, frame denial, no-referrer policy, content-type protection, and a restrictive browser permissions policy.

## Untrusted content

Evidence titles, sources, bodies, claim notes, filter inputs, and query messages are untrusted. Jinja autoescaping remains enabled; evidence bodies render inside escaped `<pre>` elements. SQL statements use bound parameters. The app does not render user HTML, call a model with tool authority, or send external messages. Evidence text sent to a model is treated as data, and the model's answer passes the output checks above before anything is shown.

## Network boundary

Runtime assets are local. CSP permits connections, forms, scripts, styles, and images only from the same origin, except inline data images if later needed. The application's one runtime HTTP client is the optional, server-side Bedrock gateway (`app/modernization/bedrock.py`, standard library, about 8 second timeout), which calls the FDE gateway and is active only when `FDE_GATEWAY_KEY` is set. The browser never calls Bedrock, so the CSP is unchanged. Browser QA must still start each fresh context with external name resolution denied before first navigation; CSP is defense in depth, not proof of the browser harness boundary.
