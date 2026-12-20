"""Choose the one policy document that applies to a claim's loss date.

See docs/tickets/week2-02-document-for-claim.md. Everything compared here was read from
the documents themselves (``app.modernization.policy_documents``), never a file name or
folder. When no single document can be chosen, the claim gets none: wording from another
term or version is never used as a stand-in.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from app.modernization.policy_documents import PolicyDocument

NO_DOCUMENT_MESSAGE = "No policy document on file covers this claim's loss date."
UNCLEAR_MESSAGE = (
    "More than one policy document on file could apply on this claim's loss date, and none "
    "of them says it replaces the others, so none is used."
)

# What a claim's document page and retrieval API say about the amounts a document prints
# (docs/adr/0006): shown as printed, but never the claim's coverage.
UNMIGRATED_COVERAGE_NOTE = (
    "This claim's limit or deductible was not migrated, and its coverage record holds no "
    "figure for it. Any amount below is as this document prints it: not the recorded "
    "coverage; an adjuster checks it before use."
)
SNAPSHOT_COVERAGE_NOTE = (
    "Coverage figures for this claim come only from its frozen coverage snapshot, not from "
    "this document."
)


def coverage_note(unmigrated: bool) -> str:
    """The note on a claim's printed policy amounts: ``unmigrated`` when a limit or
    deductible on the claim was not migrated."""
    return UNMIGRATED_COVERAGE_NOTE if unmigrated else SNAPSHOT_COVERAGE_NOTE


# Dated 2027 and either scheduled changes or wrong dates. Held until Dana answers open
# question 2 (docs/week2/spec.md); without this they would start to apply in 2027.
HELD_DOCUMENT_IDS = frozenset(
    {
        "JVM-DOC-HO-36699-2026-A1",
        "JVM-DOC-HO-54059-2026-A1",
        "JVM-DOC-HO-57058-2026-A1",
    }
)


@dataclass(frozen=True, slots=True)
class DocumentChoice:
    """The chosen document, or ``None`` and the plain sentence that says why."""

    document: PolicyDocument | None
    message: str = ""


def document_for_claim(
    claim: dict[str, Any], documents: Iterable[PolicyDocument], *, today: date | None = None
) -> DocumentChoice:
    today = today or datetime.now(UTC).date()
    try:
        loss_date = date.fromisoformat(claim["incident_date"])
    except ValueError:
        return DocumentChoice(None, NO_DOCUMENT_MESSAGE)
    on_policy = {d.document_id: d for d in documents if d.policy_number == claim["policy_number"]}
    candidates = {
        document_id: document
        for document_id, document in on_policy.items()
        if document.term_start <= loss_date <= document.term_end
        and document.effective_date <= loss_date
        and document.issued_date <= today
        and document_id not in HELD_DOCUMENT_IDS
    }
    replaced: set[str] = set()
    for document in candidates.values():
        replaced |= _replaced_by(document, on_policy)
    latest = [document for key, document in candidates.items() if key not in replaced]
    if len(latest) == 1:
        return DocumentChoice(latest[0])
    return DocumentChoice(None, UNCLEAR_MESSAGE if candidates else NO_DOCUMENT_MESSAGE)


def _replaced_by(document: PolicyDocument, on_policy: dict[str, PolicyDocument]) -> set[str]:
    """Every earlier version this one replaces, directly or through another version.

    The chain also runs through versions that aren't candidates themselves.
    """
    found: set[str] = set()
    earlier = document.replaces
    while earlier is not None and earlier not in found:
        found.add(earlier)
        earlier = on_policy[earlier].replaces if earlier in on_policy else None
    return found
