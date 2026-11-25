"""Purchase History — shared, pure read logic — Phase 77.

Extracted from Phase 76's tool_get_purchase_history() so the AI tool
(agent_core/llm/tools.py) and the new read-only REST endpoint
(fastapi_service/routers/purchase_history.py, backing the new
/purchase-history page) call ONE implementation, never two. No behavior
change from Phase 76: same fields, same NOT_AVAILABLE handling, same
20-voucher bound, same canonical_customer_id matching against
TallyHistoricalStore's already-ingested "purchase" records. Reads only —
never writes to TallyHistoricalStore, never touches outstanding_data.xlsx
or any other business-data file, never calls the Tally connector itself.
"""
from __future__ import annotations

from typing import Any


def get_purchase_history_for_party(identity: dict[str, Any]) -> dict[str, Any]:
    """`identity` must already be a RESOLVED _resolve_customer_identity()
    result (has `canonical_customer_id` and `display_name`) — this
    function never resolves identity itself, so each caller decides how
    a name becomes an identity (the chat tool: free text from Claude; the
    REST endpoint: a query param from the already-selected page state)."""
    from agent_core.tally_history.store import get_tally_historical_store

    store = get_tally_historical_store()
    meta = store.get_meta()

    if store.count("purchase") == 0:
        return {
            "status": "NOT_AVAILABLE",
            "reason": "No real Purchase vouchers have been ingested from Tally yet in this environment.",
            "canonical_customer_id": identity["canonical_customer_id"],
            "display_name": identity["display_name"],
            "last_tally_sync_at": meta.get("last_run_at"),
        }

    records = [
        r["data"] for r in store.list_all("purchase")
        if r.get("data", {}).get("canonical_customer_id") == identity["canonical_customer_id"]
    ]
    if not records:
        return {
            "status": "NOT_AVAILABLE",
            "reason": f"No real Purchase vouchers have been recorded against {identity['display_name']} yet.",
            "canonical_customer_id": identity["canonical_customer_id"],
            "display_name": identity["display_name"],
            "last_tally_sync_at": meta.get("last_run_at"),
        }

    # Most recent first — same convention Phase 76 established.
    records.sort(key=lambda r: r.get("date") or "", reverse=True)

    # Data minimization — only the real, already-extracted fields; never
    # the internal stable_record_key or ingestion bookkeeping. Bounded to
    # the most recent 20 vouchers, same convention as every other
    # list-returning tool in this codebase.
    vouchers = [
        {"voucher_no": r.get("voucher_no"), "date": r.get("date"), "amount": r.get("amount")}
        for r in records[:20]
    ]
    return {
        "status": "OBSERVED",
        "canonical_customer_id": identity["canonical_customer_id"],
        "display_name": identity["display_name"],
        "total_purchase_amount": sum(r.get("amount") or 0 for r in records),
        "voucher_count": len(records),
        "vouchers": vouchers,
        "last_tally_sync_at": meta.get("last_run_at"),
    }
