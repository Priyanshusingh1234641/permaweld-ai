"""Purchase History API — Phase 77.

Thin HTTP layer only — all real logic lives in
agent_core.tally_history.purchase_history.get_purchase_history_for_party()
(framework-agnostic, independently testable, the EXACT same function
agent_core/llm/tools.py::tool_get_purchase_history() calls — one
implementation, two callers). Role re-checked here as defense-in-depth
even though Express already gates it
(server/src/routes/purchaseHistory.routes.ts), matching this codebase's
existing convention (outstanding_intelligence.py, agent_core_test.py).

READ ONLY — no endpoint here can modify TallyHistoricalStore,
outstanding_data.xlsx, or any other business-data file, and none can
execute a payment or touch the Tally connector itself.
"""
from __future__ import annotations

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException

router = APIRouter()


def _require_md(role: str) -> None:
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role '{role}' is not permitted to access Purchase History (md only)")


@router.get("/by-party")
def by_party(role: str, party: str = "", canonical_customer_id: str = ""):
    _require_md(role)

    from agent_core.llm.tools import _resolve_customer_identity
    from agent_core.tally_history.purchase_history import get_purchase_history_for_party

    identity = _resolve_customer_identity(party or None, canonical_customer_id or None)
    if not identity["resolved"]:
        return {"status": identity["status"], "reason": identity["reason"]}
    return get_purchase_history_for_party(identity)
