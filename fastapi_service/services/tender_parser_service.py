"""Tender Parser — orchestration, MASTER TASK v4, Phase 4.

Lives in fastapi_service (not agent_core), same convention as the other
MASTER TASK v4 services. md/desk2 — the exact same real RBAC gate the
existing Tender page already uses (TENDER_ROLES); this module never
broadens it.
"""
from __future__ import annotations

from typing import Any

ALLOWED_ROLES = frozenset({"md", "desk2"})


def _require_allowed(role: str, action: str) -> None:
    if role not in ALLOWED_ROLES:
        raise PermissionError(f"role {role!r} is not authorized to {action}")


def parse_tender(pdf_bytes: bytes, role: str, username: str, source_filename: str) -> dict[str, Any]:
    """Runs the real Claude extraction on a tender PDF and saves it as a
    review-pending draft — nothing is written into the real tender
    module until a human reviews and approves it (see approve_draft)."""
    _require_allowed(role, "parse a tender document")

    from document_reader import extract_tender_from_pdf

    extraction = extract_tender_from_pdf(pdf_bytes)

    from agent_core.tender_parser.tender_draft_store import get_tender_draft_store

    return get_tender_draft_store().save_draft(extraction, source_filename, created_by=username)


def list_drafts(role: str, status: str | None = None) -> dict[str, Any]:
    _require_allowed(role, "view tender drafts")
    from agent_core.tender_parser.tender_draft_store import get_tender_draft_store

    return {"drafts": get_tender_draft_store().list_all(status)}


def get_draft(draft_id: str, role: str) -> dict[str, Any]:
    _require_allowed(role, "view tender drafts")
    from agent_core.tender_parser.tender_draft_store import get_tender_draft_store

    record = get_tender_draft_store().get(draft_id)
    if record is None:
        raise KeyError(f"no tender draft with id {draft_id!r}")
    return record


def approve_draft(draft_id: str, role: str, username: str, entry: dict[str, Any]) -> dict[str, Any]:
    """The human-reviewed, human-edited entry (offer_no/client_name/etc,
    one row — matching what the EXISTING tender module's own save form
    already sends) is saved via the EXISTING
    `routers.tender.save_tender_entry()` function, called directly — the
    exact same tender_data.xlsx write + cross-desk Won/Lost notification
    logic every other saved tender already goes through, never a
    second, duplicate write path. The draft's own deadline fields stay
    on this draft record (now approved) for deadline_reminders.py to
    keep reading — the existing tender module's schema has no deadline
    columns and is never modified to add any."""
    _require_allowed(role, "approve a tender draft")

    from routers.tender import SavedTenderEntry
    from routers.tender import save_tender_entry as _save_tender_entry

    from agent_core.tender_parser.tender_draft_store import get_tender_draft_store

    store = get_tender_draft_store()
    record = store.get(draft_id)
    if record is None:
        raise KeyError(f"no tender draft with id {draft_id!r}")
    if record["status"] != "draft":
        raise ValueError(f"draft {draft_id!r} was already decided ({record['status']!r})")

    # save_tender_entry enforces the desk permission matrix and stamps
    # ownership from these two fields (2026-12-03 rework). This call site
    # has already validated `role` via _require_allowed above, so the
    # approving reviewer is the right owner for the entry being created —
    # without them this path got a 403 from its own save.
    # Override rather than **-splat alongside: `entry` is the request body,
    # which now carries acting_role/actor of its own, and passing both ways
    # is a duplicate-keyword TypeError.
    body = SavedTenderEntry(**{**entry, "acting_role": role, "actor": username})
    _save_tender_entry(body)

    decided = store.decide(draft_id, "approved", decided_by=username, saved_offer_no=body.offer_no)

    from agent_core.integrations.audit_log import record_decision

    record_decision("tender", draft_id, "approved", username, extra={"offer_no": body.offer_no})
    return decided


def reject_draft(draft_id: str, role: str, username: str, reason: str | None = None) -> dict[str, Any]:
    _require_allowed(role, "reject a tender draft")
    from agent_core.tender_parser.tender_draft_store import get_tender_draft_store

    store = get_tender_draft_store()
    record = store.get(draft_id)
    if record is None:
        raise KeyError(f"no tender draft with id {draft_id!r}")
    if record["status"] != "draft":
        raise ValueError(f"draft {draft_id!r} was already decided ({record['status']!r})")
    decided = store.decide(draft_id, "rejected", decided_by=username)

    from agent_core.integrations.audit_log import record_decision

    record_decision("tender", draft_id, "rejected", username, reason=reason)
    return decided


def list_upcoming_deadlines(role: str) -> dict[str, Any]:
    _require_allowed(role, "view upcoming tender deadlines")
    from agent_core.tender_parser.deadline_reminders import check_upcoming_tender_deadlines

    return {"upcoming": check_upcoming_tender_deadlines()}


def run_deadline_reminder_sweep() -> dict[str, Any]:
    """The one function the scheduler (and the manual trigger) calls —
    never role-gated since it is system/internal-only, same convention
    as sweep_now()'s own scheduler entry point."""
    from agent_core.tender_parser.deadline_reminders import push_tender_deadline_notifications

    pushed = push_tender_deadline_notifications()
    return {"status": "completed", "notifications_sent": [n["id"] for n in pushed]}
