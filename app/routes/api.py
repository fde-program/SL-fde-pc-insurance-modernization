from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from app.auth import require_permission
from app.domain import Permission
from app.legacy.coverage import coverage_view
from app.modernization.claim_document import coverage_note
from app.modernization.claim_summary import unmigrated_coverage
from app.modernization.local_baseline import relationship_export

router = APIRouter(prefix="/api")


@router.get("/health")
def health(request: Request) -> dict[str, str]:
    return {
        "status": "ok",
        "application": "juniper-vale-loss-desk",
        "environment": request.app.state.settings.environment_name,
    }


@router.get("/policies")
def policies(request: Request, q: str = ""):
    require_permission(request, Permission.VIEW_POLICY)
    return {"items": request.app.state.repositories.list_policies(q)}


@router.get("/claims/{claim_number}")
def claim(request: Request, claim_number: str):
    require_permission(request, Permission.VIEW_CLAIM)
    item = request.app.state.repositories.get_claim(claim_number)
    if item is None:
        raise HTTPException(status_code=404, detail="Claim not found.")
    return item


@router.get("/claims/{claim_number}/retrieval")
def retrieval(request: Request, claim_number: str, q: str = Query(min_length=2, max_length=200)):
    require_permission(request, Permission.VIEW_CLAIM)
    outcome = request.app.state.retriever.find(claim_number, q)
    item = request.app.state.repositories.get_claim(claim_number)
    return {
        "mode": outcome.mode,
        "reason": outcome.reason,
        "limitations": (
            "Searches only this claim's evidence notes and the one policy document chosen for "
            "its loss date. Results are the closest records, not an answer or a decision."
        ),
        # Policy passages are as printed, as on the document page; this says what their
        # amounts are not (docs/adr/0006). None when there is no such claim.
        "coverage_note": (
            None
            if item is None
            else coverage_note(unmigrated_coverage(coverage_view(item["coverage_snapshot"])))
        ),
        "hits": [
            {
                "evidence_number": hit.evidence_number,
                "passage_id": hit.passage_id,
                "title": hit.title,
                "excerpt": hit.excerpt,
                "score": hit.score,
            }
            for hit in outcome.hits
        ],
    }


@router.get("/relationships")
def relationships(request: Request):
    require_permission(request, Permission.VIEW_SYSTEM)
    return {
        "mode": "relational-export-not-neo4j",
        **relationship_export(request.app.state.repositories),
    }
