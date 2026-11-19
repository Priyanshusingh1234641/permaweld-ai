import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set, invalidate

router = APIRouter()


class DispatchUpdate(BaseModel):
    product_name: str
    quantity: float
    reference: str = ""


@router.get("/summary")
def summary():
    from utils.stock_loader import get_stock_summary
    data, _ = get_or_set("stock:summary", ttl=60, loader=get_stock_summary)
    return data


@router.get("/products")
def products(category: str | None = None):
    from utils.stock_loader import get_product_list
    data, _ = get_or_set(f"stock:products:{category or 'all'}", ttl=60,
                          loader=lambda: get_product_list(category))
    return {"products": data}


# RBAC audit fix (2026-11-19, Fix 1) — quantity-only availability view
# (item/qty/unit, no value) for server/src/routes/stock.routes.ts's own
# desk1/desk2 branch. Never reads get_stock_summary()'s total_value or
# any other valuation figure.
@router.get("/products/availability")
def products_availability(category: str | None = None):
    from utils.stock_loader import get_product_availability, get_stock_quantity_freshness
    data, _ = get_or_set(f"stock:products-availability:{category or 'all'}", ttl=60,
                          loader=lambda: get_product_availability(category))
    freshness = get_stock_quantity_freshness()
    return {"products": data, "reportDate": freshness.get("report_date")}


@router.get("/products/{product_name}")
def product_detail(product_name: str):
    from utils.stock_loader import get_product_details
    detail = get_product_details(product_name)
    if not detail:
        raise HTTPException(status_code=404, detail="Product not found")
    return detail


@router.get("/dispatch-log")
def dispatch_log():
    # Bug found and fixed this session (Batch 4 / next-app migration):
    # this route pre-existed but had no caller until now (confirmed by
    # grep — no Express pass-through, no web/ page). Deliveries still in
    # transit have a blank "Delivery Date" cell, which pandas represents
    # as float NaN, not empty string — `df.to_dict()` then handed a raw
    # NaN straight to Python's stdlib `json.dumps` (via FastAPI's default
    # JSONResponse), which rejects NaN as non-compliant JSON and 500'd
    # on every real call. Fix is at this API boundary only — replacing
    # NaN/NaT with None (→ JSON null) — utils/stock_loader.py's parsing
    # itself is untouched.
    from utils.stock_loader import get_dispatch_df
    df, _ = get_or_set("stock:dispatch", ttl=60, loader=get_dispatch_df)
    if df.empty:
        return {"rows": []}
    clean = df.astype(object).where(pd.notnull(df), None)
    return {"rows": clean.to_dict(orient="records")}


@router.post("/dispatch")
def record_dispatch(body: DispatchUpdate):
    from utils.stock_loader import update_stock_dispatch
    ok = update_stock_dispatch(body.product_name, body.quantity, body.reference)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to record dispatch")
    invalidate("stock:")  # only stock's own cache entries, not overview/search
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Confirmed Dispatch Stock Ledger (Stock Quantity Update — Phase 3/4).
# See services/dispatch_ledger.py for the full design rationale. RBAC is
# enforced at the Express layer (server/src/routes/stock.routes.ts,
# requireRole("md","desk4") — the SAME STOCK_ROLES convention the
# pre-existing POST /dispatch above already uses); `actor_username` below
# is trusted exactly the way invoices.py / agentCoreApprovals.routes.ts
# already trust Express-forwarded identity — FastAPI never independently
# verifies JWTs anywhere in this codebase.
# ---------------------------------------------------------------------------

class ActorIdentity(BaseModel):
    actor_username: str
    actor_role: str = ""


@router.post("/dispatch-ledger/opening-snapshot")
def dispatch_ledger_opening_snapshot(body: ActorIdentity):
    """Idempotent — calling this again after a snapshot already exists
    returns the EXISTING snapshot unchanged (never silently moves the
    cutoff date); see initialize_opening_snapshot()'s own docstring."""
    from services.dispatch_ledger import initialize_opening_snapshot
    return initialize_opening_snapshot(actor=body.actor_username)


@router.get("/dispatch-ledger/opening-snapshot")
def dispatch_ledger_get_opening_snapshot():
    from services.dispatch_ledger import get_opening_snapshot
    snapshot = get_opening_snapshot()
    if snapshot is None:
        return {"initialized": False, "snapshot": None}
    return {"initialized": True, "snapshot": snapshot}


@router.get("/dispatch-ledger")
def dispatch_ledger_list(status: str | None = None):
    from services.dispatch_ledger import list_ledger
    return {"entries": list_ledger(status=status)}


@router.get("/dispatch-ledger/{ledger_id}/calculated-stock")
def dispatch_ledger_calculated_stock(ledger_id: str):
    from services.dispatch_ledger import get_calculated_stock, list_ledger
    entry = next((e for e in list_ledger() if e["ledger_id"] == ledger_id), None)
    if entry is None:
        raise HTTPException(status_code=404, detail="No such dispatch candidate")
    if not entry.get("product_key"):
        return {"status": entry["status"], "reason": "Product identity is unresolved for this candidate."}
    return get_calculated_stock(entry["product_key"])


@router.post("/dispatch-ledger/{ledger_id}/confirm")
def dispatch_ledger_confirm(ledger_id: str, body: ActorIdentity):
    from services.dispatch_ledger import confirm_dispatch
    result = confirm_dispatch(ledger_id, actor=body.actor_username)
    if not result["ok"]:
        if result["error"] == "not_found":
            raise HTTPException(status_code=404, detail=result["detail"])
        # insufficient_stock_review / reconciliation_required /
        # unmapped_product_review / ambiguous_product_review — a valid,
        # expected "flagged for review, not posted" outcome per the
        # approved rules, not a server error. 409 communicates "the
        # action was understood but could not be applied as-is". A plain
        # string detail (not a nested object) — server/src/middleware/
        # errorHandler.ts forwards FastAPI's `detail` verbatim as
        # `{error: detail}`, and the frontend's describeError() only
        # knows how to render a string there (confirmed by inspection of
        # every OTHER 409 in this codebase except learning.py's, which
        # bypasses describeError with its own bespoke handling).
        raise HTTPException(status_code=409, detail=f"{result['error']}: {result['detail']}")
    invalidate("stock:")  # only stock's own cache entries
    return result


@router.get("/dispatch-quarantine")
def dispatch_quarantine_list():
    from services.dispatch_ledger import ensure_quarantine_seeded
    return {"entries": ensure_quarantine_seeded()}


@router.get("/dispatch-log-raw")
def dispatch_log_raw():
    """Read-only exposure of data/dispatch_log.json — the write-only
    audit trail the pre-existing update_stock_dispatch() has always
    appended to but nothing ever read back (see services/
    dispatch_ledger.py's get_raw_dispatch_log_with_quarantine_flags()
    docstring for why this is a NEW route rather than an extension of the
    pre-existing, unrelated GET /dispatch-log above). Entries are tagged
    with their quarantine status, never hidden or removed."""
    from services.dispatch_ledger import get_raw_dispatch_log_with_quarantine_flags
    return {"entries": get_raw_dispatch_log_with_quarantine_flags()}
