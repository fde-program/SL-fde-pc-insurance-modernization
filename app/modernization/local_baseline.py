from __future__ import annotations

import re
from dataclasses import dataclass

from app.db import connect
from app.modernization.contracts import (
    EvidenceRetriever,
    ModelRequest,
    ModelResult,
    RetrievalHit,
    ToolSpec,
)
from app.repositories import Repositories

WORD_RE = re.compile(r"[a-z0-9]{2,}")
# Too common to say what a question is about. "jvm" starts every record number.
COMMON_WORDS = frozenset(
    "about after all also am an and any are as at be because been before being but by can could"
    " did do does doing don for from get got had has have he her him his how if in into is isn it"
    " its just ll me my myself no not of off on or our out re say says she should so some than"
    " that the their them then there these they this those to too up us ve was we were what when"
    " where which while who whom why will with would yes you your yourself jvm".split()
)


def search_terms(query: str) -> set[str]:
    return {_singular(word) for word in set(WORD_RE.findall(query.lower())) - COMMON_WORDS}


def _singular(word: str) -> str:
    """Undo a simple plural, so "deductible" and "deductibles" are the same whole word."""
    if len(word) > 4 and word.endswith("ies"):
        return f"{word[:-3]}y"
    if len(word) > 4 and word.endswith(("sses", "shes", "ches", "xes", "zes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def word_score(terms: set[str], text: str) -> float:
    """Share of the terms found in the text as whole words, never as part of a longer one.

    ``terms`` come from ``search_terms``. A simple plural counts as the same word.
    """
    if not terms:
        return 0.0
    words = {_singular(word) for word in WORD_RE.findall(text.lower())}
    return len(terms & words) / len(terms)


class DeterministicSummaryGateway:
    """Safe local fallback, not an LLM and not a semantic model."""

    def complete(self, request: ModelRequest) -> ModelResult:
        words = request.input_text.split()
        clipped = " ".join(words[: request.max_output_units])
        output = f"Deterministic local summary: {clipped}"
        return ModelResult(
            provider="local-rules",
            model="extractive-v1",
            output_text=output,
            input_units=len(words),
            output_units=len(output.split()),
            estimated_cost_usd=0.0,
            fallback_used=True,
        )


@dataclass(slots=True)
class KeywordEvidenceRetriever(EvidenceRetriever):
    """The starter's evidence-only baseline. The app itself uses ``ClaimSearch``."""

    repositories: Repositories

    def search(self, claim_number: str, query: str, *, limit: int = 5) -> list[RetrievalHit]:
        terms = search_terms(query)
        if not terms:
            return []
        claim = self.repositories.get_claim(claim_number)
        if claim is None:
            return []
        ranked: list[RetrievalHit] = []
        for evidence in claim["evidence"]:
            score = word_score(
                terms, f"{evidence['title']} {evidence['category']} {evidence['body']}"
            )
            if score == 0:
                continue
            excerpt = evidence["body"][:180]
            ranked.append(
                RetrievalHit(
                    evidence_number=evidence["evidence_number"],
                    title=evidence["title"],
                    excerpt=excerpt,
                    score=round(score, 3),
                )
            )
        return sorted(ranked, key=lambda item: (-item.score, item.evidence_number))[:limit]


TOOL_SPECS = (
    ToolSpec(
        name="get_claim_snapshot",
        description="Read a claim, its policy snapshot, and current status.",
        input_schema={
            "type": "object",
            "properties": {"claim_number": {"type": "string", "pattern": "^JVM-CL-"}},
            "required": ["claim_number"],
            "additionalProperties": False,
        },
        permission="view_claim",
    ),
    ToolSpec(
        name="list_claim_evidence",
        description="List evidence metadata without changing evidence or claim state.",
        input_schema={
            "type": "object",
            "properties": {"claim_number": {"type": "string", "pattern": "^JVM-CL-"}},
            "required": ["claim_number"],
            "additionalProperties": False,
        },
        permission="view_claim",
    ),
)


def relationship_export(repositories: Repositories) -> dict[str, list[dict[str, str]]]:
    """Relational export of claim relationships; it does not run a graph database."""

    nodes: list[dict[str, str]] = []
    edges: list[dict[str, str]] = []
    with connect(repositories.database_path) as connection:
        policies = connection.execute(
            "SELECT policy_number, holder_name FROM policies ORDER BY policy_number"
        ).fetchall()
        claims = connection.execute(
            """
            SELECT c.claim_number, c.status, p.policy_number FROM claims c
            JOIN policies p ON p.id = c.policy_id ORDER BY c.claim_number
            """
        ).fetchall()
        evidence = connection.execute(
            """
            SELECT e.evidence_number, e.category, c.claim_number FROM evidence e
            JOIN claims c ON c.id = e.claim_id ORDER BY e.evidence_number
            """
        ).fetchall()
    for policy in policies:
        nodes.append(
            {"id": policy["policy_number"], "kind": "policy", "label": policy["holder_name"]}
        )
    for claim in claims:
        nodes.append({"id": claim["claim_number"], "kind": "claim", "label": claim["status"]})
        edges.append(
            {
                "source": claim["claim_number"],
                "target": claim["policy_number"],
                "type": "CLAIMS_AGAINST",
            }
        )
    for item in evidence:
        nodes.append({"id": item["evidence_number"], "kind": "evidence", "label": item["category"]})
        edges.append(
            {
                "source": item["evidence_number"],
                "target": item["claim_number"],
                "type": "SUPPORTS",
            }
        )
    return {"nodes": nodes, "edges": edges}
