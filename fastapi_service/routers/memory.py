"""AI Memory, Consent, Preferences & Learning Foundation API — Phase 66.

Thin HTTP layer only — all real logic lives in agent_core/memory/ and
agent_core/learning/ (framework-agnostic, independently testable). Every
per-user endpoint's `username` IS the identity doing the asking — Express
always forwards `req.user!.username` here, never a client-supplied value
(server/src/routes/memory.routes.ts), and every store method that writes
additionally requires `acting_username == username` as defense-in-depth —
so there is no request shape that can read or change a DIFFERENT user's
memory, consent, or preferences. This is the per-individual-user isolation
this phase's audit found no existing store had ever needed before.

Memory/consent/preferences endpoints: any authenticated role (own data
only). Example-proposal review and dataset-snapshot endpoints: MD-only,
matching every other export/approval endpoint in this codebase.
"""
from __future__ import annotations

from typing import Any

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()


class RoleOnlyRequest(BaseModel):
    role: str


class UsernameRequest(BaseModel):
    username: str


class SetConsentRequest(BaseModel):
    username: str
    text_memory_enabled: bool | None = None
    voice_history_enabled: bool | None = None
    retention_days: int | None = None


class ListMemoryRequest(BaseModel):
    username: str
    query: str | None = None
    limit: int = 20


class DeleteConversationRequest(BaseModel):
    username: str
    conversation_id: str


class SetPreferenceRequest(BaseModel):
    username: str
    key: str
    value: str


class DeletePreferenceRequest(BaseModel):
    username: str
    key: str


# ---------------------------------------------------------------------------
# Consent
# ---------------------------------------------------------------------------
@router.post("/consent")
def get_consent(body: UsernameRequest) -> dict[str, Any]:
    from agent_core.memory.consent_store import get_consent_store

    return get_consent_store().get(body.username).to_dict()


@router.post("/consent/set")
def set_consent(body: SetConsentRequest) -> dict[str, Any]:
    from agent_core.memory.consent_store import UnauthorizedConsentChangeError, get_consent_store

    try:
        record = get_consent_store().set(
            body.username,
            text_memory_enabled=body.text_memory_enabled,
            voice_history_enabled=body.voice_history_enabled,
            retention_days=body.retention_days,
            acting_username=body.username,
        )
    except UnauthorizedConsentChangeError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return record.to_dict()


# ---------------------------------------------------------------------------
# Conversation memory
# ---------------------------------------------------------------------------
@router.post("/conversation")
def list_conversation_memory(body: ListMemoryRequest) -> dict[str, Any]:
    from agent_core.memory.conversation_memory_store import get_conversation_memory_store

    store = get_conversation_memory_store()
    limit = min(max(body.limit, 1), 100)
    entries = store.search(body.username, body.query, limit=limit) if body.query else store.get_recent(body.username, limit=limit)
    return {"entries": [e.to_dict() for e in entries], "total_stored": store.count(body.username)}


@router.post("/conversation/delete")
def delete_conversation(body: DeleteConversationRequest) -> dict[str, Any]:
    from agent_core.memory.conversation_memory_store import get_conversation_memory_store

    deleted = get_conversation_memory_store().delete_conversation(body.username, body.conversation_id)
    return {"deleted_count": deleted}


@router.post("/conversation/delete-all")
def delete_all_conversation_memory(body: UsernameRequest) -> dict[str, Any]:
    from agent_core.memory.conversation_memory_store import get_conversation_memory_store

    deleted = get_conversation_memory_store().delete_all(body.username)
    return {"deleted_count": deleted}


# ---------------------------------------------------------------------------
# Preferences
# ---------------------------------------------------------------------------
@router.post("/preferences")
def list_preferences(body: UsernameRequest) -> dict[str, Any]:
    from agent_core.memory.preferences_store import get_preferences_store

    result = get_preferences_store().get_all(body.username)
    return {
        "confirmed": [r.to_dict() for r in result["confirmed"]],
        "inferred": [r.to_dict() for r in result["inferred"]],
    }


@router.post("/preferences/set")
def set_preference(body: SetPreferenceRequest) -> dict[str, Any]:
    from agent_core.memory.preferences_store import (
        UnauthorizedPreferenceChangeError,
        UnknownPreferenceKeyError,
        get_preferences_store,
    )

    try:
        record = get_preferences_store().set_confirmed(body.username, body.key, body.value, acting_username=body.username)
    except UnknownPreferenceKeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except UnauthorizedPreferenceChangeError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    return record.to_dict()


@router.post("/preferences/delete")
def delete_preference(body: DeletePreferenceRequest) -> dict[str, Any]:
    from agent_core.memory.preferences_store import UnauthorizedPreferenceChangeError, get_preferences_store

    try:
        deleted = get_preferences_store().delete(body.username, body.key, acting_username=body.username)
    except UnauthorizedPreferenceChangeError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    return {"deleted": deleted}


@router.post("/preferences/delete-all")
def delete_all_preferences(body: UsernameRequest) -> dict[str, Any]:
    from agent_core.memory.preferences_store import UnauthorizedPreferenceChangeError, get_preferences_store

    try:
        count = get_preferences_store().delete_all(body.username, acting_username=body.username)
    except UnauthorizedPreferenceChangeError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    return {"deleted_count": count}


# ---------------------------------------------------------------------------
# Learning foundation — example proposal review + dataset snapshots.
# MD-only: these endpoints can list proposals from ANY user (by design —
# a reviewer must see what they're reviewing), so they are gated by role,
# not self-service like the sections above.
# ---------------------------------------------------------------------------
def _require_md(role: str, action: str) -> None:
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to {action} (md only)")


class ProposeExampleRequest(BaseModel):
    source: str
    source_record_id: str
    username: str


class ReviewExampleRequest(BaseModel):
    role: str
    username: str
    note: str | None = None


class ListExampleProposalsRequest(BaseModel):
    role: str
    status: str | None = None


@router.post("/learning/example-proposals/propose")
def propose_example(body: ProposeExampleRequest) -> dict[str, Any]:
    from agent_core.learning.example_proposals import get_example_proposal_store

    try:
        proposal = get_example_proposal_store().propose(body.source, body.source_record_id, body.username)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return proposal.to_dict()


@router.post("/learning/example-proposals/list")
def list_example_proposals(body: ListExampleProposalsRequest) -> dict[str, Any]:
    _require_md(body.role, "list example proposals")
    from agent_core.learning.example_proposals import get_example_proposal_store

    proposals = get_example_proposal_store().list_all(status=body.status)
    return {"proposals": [p.to_dict() for p in proposals]}


@router.post("/learning/example-proposals/{proposal_id}/approve")
def approve_example(proposal_id: str, body: ReviewExampleRequest) -> dict[str, Any]:
    from agent_core.learning.example_proposals import UnauthorizedExampleProposalReviewError, UnknownExampleProposalError, get_example_proposal_store

    try:
        proposal = get_example_proposal_store().approve(proposal_id, body.role, body.username, body.note)
    except UnauthorizedExampleProposalReviewError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except UnknownExampleProposalError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return proposal.to_dict()


@router.post("/learning/example-proposals/{proposal_id}/reject")
def reject_example(proposal_id: str, body: ReviewExampleRequest) -> dict[str, Any]:
    from agent_core.learning.example_proposals import UnauthorizedExampleProposalReviewError, UnknownExampleProposalError, get_example_proposal_store

    try:
        proposal = get_example_proposal_store().reject(proposal_id, body.role, body.username, body.note)
    except UnauthorizedExampleProposalReviewError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except UnknownExampleProposalError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return proposal.to_dict()


class ProposalSourceRequest(BaseModel):
    role: str


@router.post("/learning/example-proposals/{proposal_id}/source")
def get_example_proposal_source(proposal_id: str, body: ProposalSourceRequest) -> dict[str, Any]:
    """Phase 67 — lets an MD reviewer see what a proposal actually refers
    to before approving/rejecting it ("view the source/context necessary
    to evaluate a proposal"). Read-only, MD-gated the same as every other
    review endpoint in this file. Returns {"available": False} rather than
    404 when the underlying record is gone (e.g. the user since deleted
    that conversation-memory entry) — an expected, honest state per this
    module's own documented design, not an error."""
    _require_md(body.role, "view a learning example proposal's source")
    from agent_core.learning.example_proposals import SOURCE_AI_FEEDBACK, SOURCE_CONVERSATION_MEMORY, get_example_proposal_store

    proposal = get_example_proposal_store().get(proposal_id)
    if proposal is None:
        raise HTTPException(status_code=404, detail=f"Unknown proposal_id: {proposal_id}")

    if proposal.source == SOURCE_CONVERSATION_MEMORY:
        from agent_core.memory.conversation_memory_store import get_conversation_memory_store

        entry = get_conversation_memory_store().get_entry(proposal.proposed_by, proposal.source_record_id)
        if entry is None:
            return {"available": False, "source": proposal.source}
        return {
            "available": True,
            "source": proposal.source,
            "channel": entry.channel,
            "turn_role": entry.turn_role,
            "content": entry.content,
            "created_at": entry.created_at,
        }

    if proposal.source == SOURCE_AI_FEEDBACK:
        from agent_core.llm.feedback import get_ai_feedback_store

        record = next((r for r in get_ai_feedback_store().list_all() if r.feedback_id == proposal.source_record_id), None)
        if record is None:
            return {"available": False, "source": proposal.source}
        return {
            "available": True,
            "source": proposal.source,
            "question": record.question,
            "tools_used": record.tools_used,
            "grounded_answer_status": record.grounded_answer_status,
            "accepted": record.accepted,
            "issue_category": record.issue_category,
            "explanation": record.explanation,
            "question_category": record.question_category,
            "created_at": record.created_at,
        }

    return {"available": False, "source": proposal.source}


@router.post("/learning/example-proposals/{proposal_id}/delete")
def delete_example(proposal_id: str, body: RoleOnlyRequest) -> dict[str, Any]:
    from agent_core.learning.example_proposals import UnauthorizedExampleProposalReviewError, get_example_proposal_store

    try:
        deleted = get_example_proposal_store().delete(proposal_id, body.role)
    except UnauthorizedExampleProposalReviewError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    return {"deleted": deleted}


@router.post("/learning/dataset-snapshots/create")
def create_dataset_snapshot(body: RoleOnlyRequest) -> dict[str, Any]:
    import dataclasses

    from agent_core.learning.dataset_snapshots import UnauthorizedDatasetSnapshotError, get_dataset_snapshot_store

    try:
        snapshot = get_dataset_snapshot_store().create_snapshot(body.role)
    except UnauthorizedDatasetSnapshotError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    return dataclasses.asdict(snapshot)


@router.post("/learning/dataset-snapshots/list")
def list_dataset_snapshots(body: RoleOnlyRequest) -> dict[str, Any]:
    import dataclasses

    _require_md(body.role, "list dataset snapshots")
    from agent_core.learning.dataset_snapshots import get_dataset_snapshot_store

    snapshots = get_dataset_snapshot_store().list_all()
    return {"snapshots": [dataclasses.asdict(s) for s in snapshots]}


# ---------------------------------------------------------------------------
# Model registry — Part 5's "evaluation framework... compare against
# baseline... record evaluation results... do not auto-activate" ask.
# Thin pass-through to the EXISTING, already-fully-functional
# agent_core.learning.model_registry (Phase 31) — no new evaluation logic,
# this phase only exposes it over HTTP for the first time.
# ---------------------------------------------------------------------------
@router.post("/learning/model-versions/list")
def list_model_versions(body: RoleOnlyRequest) -> dict[str, Any]:
    import dataclasses

    _require_md(body.role, "list model versions")
    from agent_core.learning.model_registry import get_model_registry

    registry = get_model_registry()
    # Phase 67 — each version's own real evaluation results (metric name,
    # value, baseline comparison), via the registry's existing
    # get_evaluations(); this was already computed/stored by Phase 31 and
    # simply never surfaced over HTTP before. No new evaluation logic.
    versions = [
        {**dataclasses.asdict(v), "evaluations": [dataclasses.asdict(e) for e in registry.get_evaluations(v.version_id)]}
        for v in registry.list_all()
    ]
    return {
        "versions": versions,
        "active": dataclasses.asdict(registry.get_active()) if registry.get_active() else None,
    }
