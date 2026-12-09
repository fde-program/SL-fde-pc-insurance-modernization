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

- **What a model receives:** the claim number, loss type, incident date, status, reported account, and each evidence note's number, status, category, title and text. The policyholder's name and address, the claim location, the legacy case reference and the decision reason are never sent. Any `AS400-*` reference, exact name or address inside free text is masked before sending, and leading migration tags are stripped.
- **What is shown:** a model line is kept only if it cites exactly one evidence number on this claim. Coverage lines are built from `app/legacy/coverage.py`, never by a model, and an unmigrated generation-1 limit reads as a records gap with no number. Every line links to its evidence note, the coverage snapshot, or the evidence register.
- **Human authority (ADR 0002):** an answer that recommends approving, denying or paying, or that states a dollar amount not held by the note it cites, is rejected whole and the labeled basic summary is shown. A factual status such as "this claim was denied" is allowed. The summary cannot submit any form.
- **Logs:** one line per summary with the claim number, model, cost and whether the fallback was used. Nothing else, including errors and model text, is logged.
- **The key:** `AWS_BEARER_TOKEN_BEDROCK` is read from the environment at call time, sent only as the `Authorization` header to the Bedrock endpoint, and never stored in settings, logged, put in an error message, committed, or pasted into chat.

## Local session model

The role switcher sets an HTTP-only, same-site cookie containing one committed actor ID. It is a local development convenience, not authentication. It is safe only for the loopback local application with fixture data. A production system would require real identity, session rotation, revocation, and organizational role mapping.

Mutation forms include an HMAC CSRF token bound to the actor ID. Responses include a same-origin Content Security Policy, frame denial, no-referrer policy, content-type protection, and a restrictive browser permissions policy.

## Untrusted content

Evidence titles, sources, bodies, claim notes, filter inputs, and query messages are untrusted. Jinja autoescaping remains enabled; evidence bodies render inside escaped `<pre>` elements. SQL statements use bound parameters. The app does not render user HTML, call a model with tool authority, or send external messages. Evidence text sent to a model is treated as data, and the model's answer passes the output checks above before anything is shown.

## Network boundary

Runtime assets are local. CSP permits connections, forms, scripts, styles, and images only from the same origin, except inline data images if later needed. The application's one runtime HTTP client is the optional, server-side Bedrock gateway (`app/modernization/bedrock.py`, standard library, about 8 second timeout), active only when `AWS_BEARER_TOKEN_BEDROCK` is set. The browser never calls Bedrock, so the CSP is unchanged. Browser QA must still start each fresh context with external name resolution denied before first navigation; CSP is defense in depth, not proof of the browser harness boundary.
