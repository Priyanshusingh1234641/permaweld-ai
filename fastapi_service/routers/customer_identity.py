"""Customer Identity API — Phase 28. Thin HTTP layer only; all real logic
lives in agent_core/customer_identity/. Role enforcement happens at the
Express layer (server/src/routes/customerIdentity.routes.ts) for every
route, PLUS agent_core.customer_identity.review enforces APPROVER_ROLES
again internally for the review-resolution action specifically (the same
defense-in-depth pattern agent_core.operations.kill_switch already uses)."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai

router = APIRouter()


@router.get("/{name}")
def lookup(name: str):
    """Read-only: reports what WOULD happen for this name — never creates
    or modifies anything."""
    from agent_core.customer_identity.matcher import match_customer
    from agent_core.customer_identity.store import get_customer_identity_store

    result = match_customer(name, get_customer_identity_store())
    return {
        "status": result.status,
        "canonical_customer_id": result.canonical_customer_id,
        "candidate_canonical_id": result.candidate_canonical_id,
        "conflicting_candidate_id": result.conflicting_candidate_id,
        "tier": result.tier,
        "confidence": result.confidence,
        "reason": result.reason,
    }


class ResolveRequest(BaseModel):
    source_system: str


@router.post("/{name}/resolve")
def resolve(name: str, body: ResolveRequest):
    """Side-effecting: the real resolve-or-create entry point future
    ingestion pipelines call. Never merges two existing canonical
    customers."""
    from agent_core.customer_identity.service import resolve_or_create_canonical_customer

    return resolve_or_create_canonical_customer(name, body.source_system)


@router.get("/reviews/pending")
def pending_reviews():
    from agent_core.customer_identity.review import list_pending_reviews

    return {"reviews": list_pending_reviews()}


class ResolveReviewRequest(BaseModel):
    decision: str
    username: str
    role: str
    note: str | None = None
    # Added this pass — required only for a CONFLICT review (two plausible
    # candidates); ignored/unnecessary for an ordinary single-candidate
    # review, where the existing matched_canonical_id remains the default.
    target_canonical_customer_id: str | None = None


@router.post("/reviews/{review_id}/resolve")
def resolve_review_endpoint(review_id: str, body: ResolveReviewRequest):
    from agent_core.customer_identity.review import UnauthorizedIdentityReviewError, resolve_review

    try:
        return resolve_review(review_id, body.decision, body.username, body.role, body.note, target_canonical_customer_id=body.target_canonical_customer_id)
    except UnauthorizedIdentityReviewError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except (KeyError, ValueError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/360/{canonical_customer_id}")
def customer_360(canonical_customer_id: str):
    from agent_core.customer_identity.customer_360 import build_customer_360

    return build_customer_360(canonical_customer_id)


class PopulateRequest(BaseModel):
    role: str
    source_systems: list[str] | None = None


@router.post("/populate/preview")
def populate_preview(body: PopulateRequest):
    """Phase 33 — READ-ONLY dry run. Never mutates the identity store; see
    agent_core.customer_identity.population.preview_population()."""
    from agent_core.customer_identity.population import UnauthorizedPopulationError, preview_population

    try:
        return preview_population(body.source_systems, role=body.role)
    except UnauthorizedPopulationError as e:
        raise HTTPException(status_code=403, detail=str(e))


@router.post("/populate")
def populate(body: PopulateRequest):
    """Phase 33 — REAL population run against the real identity store,
    through the existing resolve_or_create_canonical_customer() engine
    only. See agent_core.customer_identity.population.run_population()."""
    from agent_core.customer_identity.population import UnauthorizedPopulationError, run_population

    try:
        return run_population(body.source_systems, role=body.role)
    except UnauthorizedPopulationError as e:
        raise HTTPException(status_code=403, detail=str(e))
