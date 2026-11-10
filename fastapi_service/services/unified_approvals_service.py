"""Unified Approvals — MASTER TASK v4, Phase 7.

"ONE unified /approvals page (md) lists all pending actions (quotes,
payment reminders, stock/dispatch saves, outbound messages)." Each
underlying store (RfqDraftStore, PaymentChaserDraftStore,
ChallanDraftStore, TenderDraftStore, WhatsAppOutboundDraftStore, and the
pre-existing ApprovalEngine for management-insight actions) keeps its
own already-tested approve/reject logic completely unchanged — this
module only ever READS each one's own `list_all(status=...)`/`list()`
and normalizes the result into one shape. Reject is the one action this
module can safely offer generically (every underlying reject_* function
takes no extra, type-specific input); approve stays a link to the
item's own originating page, since each draft type's real approve form
needs its own type-specific input (a client name, edited challan
entries, a channel/language choice, a full tender entry) that a single
generic button can never correctly capture without silently guessing —
"rejected -> back to the originating page" is handled naturally here:
`related_page` is present on every item regardless of decision.
"""
from __future__ import annotations

from typing import Any

ALLOWED_ROLES = frozenset({"md"})


def _require_md(role: str, action: str) -> None:
    if role not in ALLOWED_ROLES:
        raise PermissionError(f"role {role!r} is not authorized to {action} (md only)")


def _rfq_items() -> list[dict[str, Any]]:
    from agent_core.quotation.rfq_draft_store import get_rfq_draft_store

    items = []
    for r in get_rfq_draft_store().list_all(status="draft"):
        customer = r["draft"].get("customer_name") or "an unnamed customer"
        items.append({
            "source_type": "rfq",
            "item_id": r["draft_id"],
            "title": f"RFQ quotation for {customer}",
            "summary": r.get("rfq_text", "")[:200],
            "created_at": r["created_at"],
            "created_by": r["created_by"],
            "related_page": "/quotations?tab=rfq",
        })
    return items


def _payment_chaser_items() -> list[dict[str, Any]]:
    from agent_core.collection_intelligence.payment_chaser_draft_store import get_payment_chaser_draft_store

    items = []
    for r in get_payment_chaser_draft_store().list_all(status="draft"):
        chaser = r["chaser"]
        items.append({
            "source_type": "payment_chaser",
            "item_id": r["draft_id"],
            "title": f"Payment reminder — {chaser['client_name']}",
            "summary": f"Tier {chaser['tier']}, {chaser['risk']} risk, Rs {chaser['total_outstanding']:,.2f} outstanding",
            "created_at": r["created_at"],
            "created_by": r["created_by"],
            "related_page": "/outstanding",
        })
    return items


def _challan_items() -> list[dict[str, Any]]:
    from agent_core.document_intake.challan_draft_store import get_challan_draft_store

    items = []
    for r in get_challan_draft_store().list_all(status="draft"):
        extraction = r["extraction"]
        customer = (extraction.get("customer_name") or {}).get("value") or "an unnamed customer"
        items.append({
            "source_type": "challan",
            "item_id": r["draft_id"],
            "title": f"Challan scan — {customer}",
            "summary": f"{len(extraction.get('items') or [])} item(s) from {r['source_filename']}",
            "created_at": r["created_at"],
            "created_by": r["created_by"],
            "related_page": "/doc-reader?tab=challan",
        })
    return items


def _tender_items() -> list[dict[str, Any]]:
    from agent_core.tender_parser.tender_draft_store import get_tender_draft_store

    items = []
    for r in get_tender_draft_store().list_all(status="draft"):
        extraction = r["extraction"]
        tender_no = (extraction.get("tender_no") or {}).get("value") or "an unnamed tender"
        buyer = (extraction.get("buyer") or {}).get("value") or ""
        items.append({
            "source_type": "tender",
            "item_id": r["draft_id"],
            "title": f"Tender — {tender_no}",
            "summary": buyer,
            "created_at": r["created_at"],
            "created_by": r["created_by"],
            "related_page": "/tender?tab=parser",
        })
    return items


def _whatsapp_outbound_items() -> list[dict[str, Any]]:
    from agent_core.whatsapp_cloud.outbound_draft_store import get_whatsapp_outbound_draft_store

    items = []
    for r in get_whatsapp_outbound_draft_store().list_all(status="draft"):
        items.append({
            "source_type": "whatsapp_outbound",
            "item_id": r["draft_id"],
            "title": f"WhatsApp — {r['template_name']} to {r['to_number']}",
            "summary": "Outbound message (TEST MODE while WHATSAPP_ENABLED is false)",
            "created_at": r["created_at"],
            "created_by": r["created_by"],
            "related_page": "/admin/settings?tab=whatsapp",
        })
    return items


def _management_action_items() -> list[dict[str, Any]]:
    """The pre-existing ApprovalEngine's own PENDING/UNDER_REVIEW
    records — real management-insight-driven actions (Phase 38/39),
    already shown on the existing /approvals page. Included here so the
    unified page is genuinely ALL pending actions, not five new ones
    plus a separate page for the one that already existed."""
    from agent_core.approval.approval_engine import get_approval_engine
    from agent_core.approval.approval_models import ApprovalState

    items = []
    engine = get_approval_engine()
    for record in engine.list():
        if record.state not in (ApprovalState.PENDING, ApprovalState.UNDER_REVIEW):
            continue
        items.append({
            "source_type": "management_action",
            "item_id": record.approval_id,
            "title": record.context.recommended_action,
            "summary": record.context.reason,
            "created_at": record.created_at.isoformat(),
            "created_by": None,
            "related_page": "/approvals",
        })
    return items


_SOURCE_COLLECTORS = {
    "rfq": _rfq_items,
    "payment_chaser": _payment_chaser_items,
    "challan": _challan_items,
    "tender": _tender_items,
    "whatsapp_outbound": _whatsapp_outbound_items,
    "management_action": _management_action_items,
}

def list_unified_pending(role: str) -> dict[str, Any]:
    _require_md(role, "view the unified approvals list")

    items: list[dict[str, Any]] = []
    errors: dict[str, str] = {}
    for source_type, collector in _SOURCE_COLLECTORS.items():
        try:
            items.extend(collector())
        except Exception as exc:  # noqa: BLE001 — one source's failure must never blank out the rest
            errors[source_type] = str(exc)

    items.sort(key=lambda i: i.get("created_at") or "", reverse=True)
    counts_by_source: dict[str, int] = {}
    for item in items:
        counts_by_source[item["source_type"]] = counts_by_source.get(item["source_type"], 0) + 1

    return {"pending": items, "total_pending": len(items), "counts_by_source": counts_by_source, "source_errors": errors}


def reject_unified_item(source_type: str, item_id: str, role: str, username: str, reason: str | None = None) -> dict[str, Any]:
    """Dispatches to the correct underlying store's own, already-tested
    reject function — never a second reject implementation. The
    ApprovalEngine's own management_action items are rejected through
    the existing /agent-core/approvals endpoint directly (not here) —
    that one already has its own real reviewer/role semantics
    (begin_review, etc.) this generic dispatcher does not try to
    replicate."""
    _require_md(role, "reject a pending action")

    if source_type == "rfq":
        from agent_core.quotation.rfq_draft_store import STATUS_REJECTED, get_rfq_draft_store

        store = get_rfq_draft_store()
        record = store.get(item_id)
        if record is None:
            raise KeyError(f"no rfq draft with id {item_id!r}")
        if record["status"] != "draft":
            raise ValueError(f"draft {item_id!r} was already decided ({record['status']!r})")
        decided = store.decide(item_id, STATUS_REJECTED, decided_by=username)
        from agent_core.integrations.audit_log import record_decision

        record_decision("rfq", item_id, "rejected", username, reason=reason)
        return decided

    if source_type == "payment_chaser":
        from services.payment_chaser_service import reject_draft

        return reject_draft(item_id, role, username, reason=reason)

    if source_type == "challan":
        from services.challan_intake_service import reject_draft

        return reject_draft(item_id, role, username, reason=reason)

    if source_type == "tender":
        from services.tender_parser_service import reject_draft

        return reject_draft(item_id, role, username, reason=reason)

    if source_type == "whatsapp_outbound":
        from services.whatsapp_cloud_service import reject_outbound_draft

        return reject_outbound_draft(item_id, role, username, reason=reason)

    raise ValueError(f"unknown source_type {source_type!r} — not a type this unified view can reject")
