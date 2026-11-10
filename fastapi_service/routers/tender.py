from datetime import datetime
from typing import Any

import pandas as pd
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set, invalidate

router = APIRouter()


# Phase 68 production audit (S4) — defense-in-depth: Express already
# validates this same shape (server/src/routes/tender.routes.ts), but this
# service's own stated security model is "backend remains the source of
# truth," and FastAPI is reachable directly by anything holding the
# internal shared secret, not only via Express. Mirrors TenderRecord/
# AwardedRecord (next-app/types/tender.ts) exactly — only offer_no (and
# client_name for a saved tender) required, matching what save_tender_entry/
# save_awarded_entry already enforced by hand; everything else optional so
# no existing legitimate caller's request shape is rejected.
class SavedTenderEntry(BaseModel):
    offer_no: str
    client_name: str
    date: str | None = None
    category: str | None = None
    address: str | None = None
    state: str | None = None
    tender_value: float | None = None
    status: str | None = None
    validity: str | None = None
    remarks: str | None = None
    product_type: str | None = None
    quantity: str | None = None
    unit: str | None = None
    service_type: str | None = None
    audit_type: str | None = None
    no_audits: str | None = None


class AwardedTenderEntry(BaseModel):
    offer_no: str
    category: str | None = None
    client_name: str | None = None
    address: str | None = None
    awarded_value: float | None = None
    po_no: str | None = None
    po_date: str | None = None
    service_type: str | None = None
    type_of_audit: str | None = None
    no_of_audits: str | None = None
    po_validity: str | None = None
    frequency: str | None = None
    scope: str | None = None
    location: str | None = None
    remarks: str | None = None


@router.get("/years")
def years():
    from utils.tender_loader import get_available_tender_years
    return {"years": get_available_tender_years()}


@router.get("/overview")
def overview(year: str | None = None):
    def compute():
        from utils.tender_loader import get_combined_tender_df, get_tender_summary
        summary = get_tender_summary(year)
        df = get_combined_tender_df(year=year)

        po_status_breakdown = []
        top_clients = []
        top_products = []
        if not df.empty:
            if "po_status" in df.columns:
                counts = df["po_status"].astype(str).value_counts().head(8)
                po_status_breakdown = [{"status": k, "count": int(v)} for k, v in counts.items()]
            if "client_name" in df.columns and "tender_value" in df.columns:
                df["tender_value"] = pd.to_numeric(df["tender_value"], errors="coerce").fillna(0)
                tc = df.groupby("client_name")["tender_value"].sum().nlargest(10)
                top_clients = [{"client": k, "value": float(v)} for k, v in tc.items()]
            if "product" in df.columns and "tender_value" in df.columns:
                tp = df.groupby("product")["tender_value"].sum().nlargest(10)
                top_products = [{"product": k, "value": float(v)} for k, v in tp.items()]

        return {**summary, "po_status_breakdown": po_status_breakdown,
                "top_clients": top_clients, "top_products": top_products}

    data, _ = get_or_set(f"tender:overview:{year or 'all'}", ttl=300, loader=compute)
    return data


@router.get("/data")
def data(year: str | None = None):
    def compute():
        from utils.tender_loader import get_combined_tender_df
        df = get_combined_tender_df(year=year)
        if df.empty:
            return {"rows": []}
        return {"rows": df.fillna("").to_dict(orient="records")}

    result, _ = get_or_set(f"tender:data:{year or 'all'}", ttl=300, loader=compute)
    return result


# ════════════════════════════════════════════════════════════
# NEW TENDER / SAVED TENDERS / AWARDED — mirrors login_dashboard.py's
# show_tender() "New Tender", "Saved Tenders" and "Awarded" tabs, backed by
# modules_data.py's tenders.json / awarded.json (separate from the Excel-based
# tender_data.xlsx that /data and /overview above read).
# ════════════════════════════════════════════════════════════

INDIAN_STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh",
    "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka",
    "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram",
    "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
    "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
    "Andaman and Nicobar Islands", "Chandigarh", "Dadra and Nagar Haveli",
    "Daman and Diu", "Delhi", "Jammu and Kashmir", "Ladakh", "Lakshadweep", "Puducherry",
]


@router.get("/meta")
def meta():
    from modules_data import get_next_offer_no

    return {"states": INDIAN_STATES, "next_offer_no": get_next_offer_no()}


@router.get("/saved")
def saved_tenders():
    from modules_data import get_tender_df

    df = get_tender_df()
    return {"rows": df.fillna("").to_dict(orient="records") if not df.empty else []}


@router.post("/saved")
def save_tender_entry(entry: SavedTenderEntry):
    from modules_data import save_tender

    body = entry.model_dump(exclude_none=True)
    body["created_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    if not save_tender(body):
        raise HTTPException(status_code=500, detail="Failed to save tender")

    # Cross-desk notification, matching login_dashboard.py's add_cross_notif calls
    # on Won/Lost — written to the same JSON inbox so the Streamlit app and any
    # future notification UI here both see it.
    status = body.get("status")
    if status in ("Won", "Lost"):
        _add_cross_notif(body, status)

    invalidate("tender:")
    return {"status": "ok"}


@router.delete("/saved/{offer_no}")
def delete_tender_entry(offer_no: str):
    from modules_data import delete_tender

    delete_tender(offer_no)
    invalidate("tender:")
    return {"status": "ok"}


@router.get("/awarded")
def awarded_list():
    from modules_data import get_awarded_df

    df = get_awarded_df()
    return {"rows": df.fillna("").to_dict(orient="records") if not df.empty else []}


@router.post("/awarded")
def save_awarded_entry(entry: AwardedTenderEntry):
    from modules_data import load_tenders, save_awarded, save_tender

    body = entry.model_dump(exclude_none=True)
    body["created_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    if not save_awarded(body):
        raise HTTPException(status_code=500, detail="Failed to save awarded order")

    tenders = load_tenders()
    for t in tenders:
        if t.get("offer_no") == body["offer_no"]:
            t["status"] = "Won"
            save_tender(t)
            break

    invalidate("tender:")
    return {"status": "ok"}


_CDN_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\cross_desk_notifications.json"


def _add_cross_notif(tender: dict, status: str):
    import json
    import os

    try:
        notifs = []
        if os.path.exists(_CDN_FILE):
            with open(_CDN_FILE, "r", encoding="utf-8") as f:
                notifs = json.load(f)

        client = tender.get("client_name", "")
        value = tender.get("tender_value", 0)
        offer_no = tender.get("offer_no", "")

        def push(to_desks, ntype, title, message):
            notifs.append({
                "id": f"CDN_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{len(notifs):03d}",
                "from_desk": "desk2",
                "to_desks": to_desks,
                "type": ntype,
                "title": title,
                "message": message,
                "data": {"offer_no": offer_no, "client": client, "value": value},
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "read_by": [],
            })

        if status == "Won":
            push(["desk1"], "tender_won", f"New Order — {client}",
                 f"Tender {offer_no} WON! Client: {client} | Value: Rs {value:,.0f} | Desk 1 — please follow up and prepare invoice.")
            push(["desk3"], "tender_won_accounts", f"Prepare Invoice — {client}",
                 f"Tender {offer_no} won. Client: {client} | Value: Rs {value:,.0f} | Please prepare billing entry.")
        elif status == "Lost":
            push(["desk1"], "tender_lost", f"Tender Lost — {client}",
                 f"Tender {offer_no} lost. Client: {client} | Value: Rs {value:,.0f} | Plan for next opportunity.")

        os.makedirs(os.path.dirname(_CDN_FILE), exist_ok=True)
        with open(_CDN_FILE, "w", encoding="utf-8") as f:
            json.dump(notifs, f, indent=2, ensure_ascii=False, default=str)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Tender Parser — MASTER TASK v4, Phase 4
# ---------------------------------------------------------------------------


def _map_permission_error(exc: PermissionError) -> HTTPException:
    return HTTPException(status_code=403, detail=str(exc))


@router.post("/parse")
async def parse_tender(file: UploadFile = File(...), role: str = "desk2", username: str = "unknown"):
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    if ext != "pdf":
        raise HTTPException(status_code=400, detail="Unsupported file type — use PDF")
    data = await file.read()

    from services.tender_parser_service import parse_tender as _parse

    try:
        return await run_in_threadpool(_parse, data, role, username, file.filename or "upload")
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


@router.get("/drafts")
def list_tender_drafts(role: str = "desk2", status: str | None = None) -> dict[str, Any]:
    from services.tender_parser_service import list_drafts

    try:
        return list_drafts(role, status)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


@router.get("/drafts/{draft_id}")
def get_tender_draft(draft_id: str, role: str = "desk2") -> dict[str, Any]:
    from services.tender_parser_service import get_draft

    try:
        return get_draft(draft_id, role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class ApproveTenderDraftRequest(BaseModel):
    role: str
    username: str
    entry: SavedTenderEntry


@router.post("/drafts/{draft_id}/approve")
def approve_tender_draft(draft_id: str, body: ApproveTenderDraftRequest) -> dict[str, Any]:
    from services.tender_parser_service import approve_draft

    try:
        return approve_draft(draft_id, body.role, body.username, body.entry.model_dump())
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


class RejectTenderDraftRequest(BaseModel):
    role: str
    username: str
    reason: str | None = None


@router.post("/drafts/{draft_id}/reject")
def reject_tender_draft(draft_id: str, body: RejectTenderDraftRequest) -> dict[str, Any]:
    from services.tender_parser_service import reject_draft

    try:
        return reject_draft(draft_id, body.role, body.username, reason=body.reason)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/deadlines/upcoming")
def upcoming_tender_deadlines(role: str = "desk2") -> dict[str, Any]:
    from services.tender_parser_service import list_upcoming_deadlines

    try:
        return list_upcoming_deadlines(role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


@router.post("/deadlines/run-reminder-sweep")
def run_tender_deadline_reminder_sweep() -> dict[str, Any]:
    from services.tender_parser_service import run_deadline_reminder_sweep

    return run_deadline_reminder_sweep()
