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
    # Mani's 21 May email asked for these; none were stored before.
    city: str | None = None
    pincode: str | None = None
    state_code: str | None = None
    client_gstin: str | None = None
    contact_person: str | None = None
    phone: str | None = None
    email: str | None = None
    status_date: str | None = None
    other_details: str | None = None
    # Express stamps these from the real session — never client-supplied.
    acting_role: str = ""
    actor: str = ""
    # Explicit, so saving a NEW entry can never silently overwrite an
    # existing one that happens to share its offer number.
    is_update: bool = False


class AwardedTenderEntry(BaseModel):
    offer_no: str
    category: str | None = None
    client_name: str | None = None
    address: str | None = None
    state: str | None = None          # was never stored, so never auto-filled
    state_code: str | None = None
    awarded_value: float | None = None
    po_no: str | None = None
    po_date: str | None = None
    # --- Product (Mani's 21 May email: these had no fields at all) ---
    product_type: str | None = None
    quantity: str | None = None
    unit: str | None = None
    delivery_date: str | None = None
    # --- Service ---
    service_type: str | None = None
    type_of_audit: str | None = None
    no_of_audits: str | None = None
    validity_from: str | None = None  # "Validity (from date - to date)"
    validity_to: str | None = None
    po_validity: str | None = None
    frequency: str | None = None
    scope: str | None = None
    location: str | None = None
    remarks: str | None = None
    other_details: str | None = None
    # Awarded-autofill bug, 2026-12-14 (Mani) - the quotation's own line
    # items, carried onto the awarded entry so a multi-line service or
    # product award keeps every line instead of collapsing into the
    # single product_type/type_of_audit box. Free-form dicts on purpose:
    # the shape is owned by agent_core.portal.linking._line_items_of(),
    # and re-declaring it here would be a second definition to drift.
    items: list[dict[str, Any]] | None = None
    # Express stamps these from the real session — never client-supplied.
    acting_role: str = ""
    actor: str = ""
    # md-only escape hatch for "one quotation can have one Awarded entry".
    confirm_replace: bool = False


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

# Was a verbatim duplicate of modules_data.INDIAN_STATES. Both now come
# from agent_core.portal.states, which also carries the GST state codes.
from agent_core.portal import GST_STATE_CODES, INDIAN_STATES  # noqa: E402


@router.get("/meta")
def meta():
    """Dropdown data for the Tender/Quotation form. `state_codes` lets the
    State Code box fill itself in from the chosen state (Mani's 21 May
    email) instead of being typed by hand."""
    from modules_data import get_next_offer_no

    return {
        "states": INDIAN_STATES,
        "state_codes": {name: code for code, name in GST_STATE_CODES.items()},
        "next_offer_no": get_next_offer_no(),
    }


@router.get("/saved")
def saved_tenders(role: str = "desk2"):
    from agent_core.portal.config import normalise_status

    try:
        rows = _tender_store().all_records(role)
    except Exception as exc:
        raise _as_http_error(exc) from exc
    for row in rows:
        row["status"] = normalise_status(row.get("status"))
    return {"rows": rows}


@router.post("/saved")
def save_tender_entry(entry: SavedTenderEntry):
    """Create or update a tender/quotation tracker entry.

    Reworked onto agent_core.portal (2026-12-03). The old version called
    modules_data.save_tender(), which matched on offer_no and OVERWROTE
    the existing record without a word — the same silent-data-loss bug the
    quotation number had. An explicit `is_update` now decides, so entering
    a number that already exists is refused instead of destroying the
    record behind it. Ownership and audit come free from the store.
    """
    body = entry.model_dump(exclude_none=True)
    for server_only in ("acting_role", "actor", "is_update"):
        body.pop(server_only, None)

    offer_no = (entry.offer_no or "").strip()
    store = _tender_store()

    try:
        if entry.is_update:
            saved = store.update(offer_no, body, role=entry.acting_role, actor=entry.actor)
        else:
            saved = store.create(body, role=entry.acting_role, actor=entry.actor)
    except Exception as exc:
        raise _as_http_error(exc) from exc

    # Cross-desk notification, matching login_dashboard.py's add_cross_notif calls
    # on Won/Lost — written to the same JSON inbox so the Streamlit app and any
    # future notification UI here both see it.
    status = body.get("status")
    if status in ("Won", "Lost"):
        _add_cross_notif(body, status)

    invalidate("tender:")
    return {"status": "ok", "offer_no": saved.get("offer_no"), "updated": bool(entry.is_update)}


@router.delete("/saved/{offer_no:path}")
def delete_tender_entry(offer_no: str, role: str = "desk2", actor: str = ""):
    try:
        _tender_store().delete(offer_no, role=role, actor=actor)
    except Exception as exc:
        raise _as_http_error(exc) from exc
    invalidate("tender:")
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Awarded module — reworked onto agent_core.portal (Mani's 21 May email).
#
# What this replaces: the old save_awarded_entry() called
# modules_data.save_awarded(), which OVERWROTE any existing entry with the
# same offer_no without a word, recorded no owner, wrote no audit entry,
# and set status "Won" only on tenders.json — so a real quotation never
# showed "Awarded" in Past Quotations, which is the half Mani actually
# asked for.
# ---------------------------------------------------------------------------

def _tender_store():
    from agent_core.portal import MODULE_TENDER, PortalStore
    from agent_core.portal.config import DEFAULT_PATHS

    # MODULE_TENDER, not MODULE_QUOTATION: the tender tracker is desk2's
    # work. Sharing the quotation module made the owner's "desk1 also
    # creates quotations" decision leak into tender tracking and left this
    # layer disagreeing with the Express gate.
    # for_paths, not a bare path: it takes the record file AND the audit
    # log from the same PortalPaths, so the two can never be isolated by
    # halves again (the 2026-12-14 leak). With DEFAULT_PATHS that is the
    # real store and the real log, exactly as before.
    return PortalStore.for_paths(
        DEFAULT_PATHS, module=MODULE_TENDER, key_field="offer_no", label="Offer number"
    )


def _awarded_store():
    from agent_core.portal import MODULE_AWARDED, PortalStore
    from agent_core.portal.config import DEFAULT_PATHS

    return PortalStore.for_paths(
        DEFAULT_PATHS, module=MODULE_AWARDED, key_field="offer_no", label="Offer number"
    )


def _as_http_error(exc: Exception) -> HTTPException:
    """Map the portal layer's own exceptions onto the right status codes,
    keeping their plain-English messages — they are written to be shown to
    the user as-is."""
    from agent_core.portal import DuplicateKeyError, PortalPermissionError
    from agent_core.portal.store import RecordNotFoundError

    if isinstance(exc, PortalPermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, DuplicateKeyError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, RecordNotFoundError):
        return HTTPException(status_code=404, detail=str(exc).strip("'"))
    return HTTPException(status_code=400, detail=str(exc))


@router.get("/offer-options")
def offer_options_list(role: str = "desk2"):
    """The searchable Offer No. dropdown for the Awarded screen: number,
    client, date and value, from BOTH quotations and the tender tracker.
    Also flags which already have an Awarded entry, so the UI can warn
    before a duplicate award instead of after."""
    from agent_core.portal import MODULE_AWARDED, require_read
    from agent_core.portal.config import DEFAULT_PATHS
    from agent_core.portal.linking import awarded_for_offer, offer_options

    try:
        require_read(MODULE_AWARDED, role)
    except Exception as exc:
        raise _as_http_error(exc) from exc

    options = offer_options(DEFAULT_PATHS)
    for option in options:
        option["already_awarded"] = awarded_for_offer(option["offer_no"], DEFAULT_PATHS) is not None
    return {"options": options}


@router.get("/chain/{offer_no:path}")
def offer_chain(offer_no: str, role: str = "desk2"):
    """Linked-records panel: Quotation <-> Awarded <-> Sales for one
    number."""
    from agent_core.portal import MODULE_AWARDED, require_read
    from agent_core.portal.config import DEFAULT_PATHS
    from agent_core.portal.linking import record_chain

    try:
        require_read(MODULE_AWARDED, role)
    except Exception as exc:
        raise _as_http_error(exc) from exc
    return record_chain(offer_no, DEFAULT_PATHS)


@router.get("/awarded")
def awarded_list(role: str = "desk2"):
    """Every desk that may read Awarded sees the whole list — these are
    DESK-owned records, and Lijo (desk1) must be able to pick Mani's entry
    to raise an invoice from it."""
    try:
        rows = _awarded_store().all_records(role)
    except Exception as exc:
        raise _as_http_error(exc) from exc

    from agent_core.portal.config import normalise_status

    for row in rows:
        row["status"] = normalise_status(row.get("status"))
    return {"rows": rows}


@router.post("/awarded")
def save_awarded_entry(entry: AwardedTenderEntry):
    from agent_core.portal.config import DEFAULT_PATHS, STATUS_AWARDED
    from agent_core.portal.linking import awarded_for_offer, find_offer, set_quotation_status

    body = entry.model_dump(exclude_none=True)
    for server_only in ("acting_role", "actor", "confirm_replace"):
        body.pop(server_only, None)

    offer_no = (entry.offer_no or "").strip()
    store = _awarded_store()

    # "One quotation can have one Awarded entry (warn if already awarded;
    # md can override)" — Mani's email. The old code just overwrote.
    existing = awarded_for_offer(offer_no, DEFAULT_PATHS)
    if existing is not None:
        if entry.acting_role != "md":
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Offer number {offer_no} is already awarded "
                    f"(P.O. {existing.get('po_no') or 'not recorded'}, "
                    f"value {existing.get('awarded_value') or 0}). "
                    "Only MD can replace an existing awarded entry."
                ),
            )
        if not entry.confirm_replace:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Offer number {offer_no} is already awarded. "
                    "Resubmit with confirm_replace=true to replace it."
                ),
            )

    try:
        if existing is not None:
            saved = store.update(offer_no, body, role=entry.acting_role, actor=entry.actor)
        else:
            saved = store.create(body, role=entry.acting_role, actor=entry.actor)
    except Exception as exc:
        raise _as_http_error(exc) from exc

    # The missing half: push "Awarded" onto the linked quotation AND/OR
    # tender so Past Quotations actually shows it.
    linked = set_quotation_status(
        offer_no, STATUS_AWARDED, actor=entry.actor, paths=DEFAULT_PATHS,
        status_date=entry.po_date or datetime.now().strftime("%Y-%m-%d"),
    )

    source = find_offer(offer_no, DEFAULT_PATHS)
    if source and source.get("status") in ("Won", "Lost"):
        _add_cross_notif({**body, "tender_value": body.get("awarded_value", 0)}, "Won")

    invalidate("tender:")
    return {
        "status": "ok",
        "offer_no": saved.get("offer_no"),
        "replaced": existing is not None,
        # Honest about what was actually linked — never claims a link that
        # does not exist (set_quotation_status returns what it touched).
        "linked_status_updated": linked,
    }



@router.put("/awarded/{offer_no:path}")
def update_awarded_entry(offer_no: str, entry: AwardedTenderEntry):
    """EDIT an existing awarded entry.

    Awarded-edit bug, 2026-12-14 (Mani). There was no edit route at all -
    POST /awarded was the only write, and for an entry that already
    existed it refused anything but an md "replace". So desk2, the desk
    that OWNS this module, could not correct its own typo.

    That restriction was never the policy. The permissions matrix has
    said desk2 = write on awarded all along, and PortalStore.update()
    already allows it (verified: require_write(MODULE_AWARDED, "desk2")
    passes). The md-only rule belongs to REPLACE, which is a different
    act: "this award is for a different deal now, overwrite it". Editing
    an award's P.O. number or value is ordinary desk work.

    So this route carries NO md check of its own. It is gated exactly
    once, by PortalStore.update()'s require_write(), the same gate every
    other awarded write goes through - rather than a second role list
    here that could drift from the matrix.

    The audit entry is written by PortalStore.update() itself: action
    "updated", the changed field NAMES, and old -> new values for every
    field in _AUDITABLE_VALUES (awarded_value, status, ...). It appends
    to the hash-chained log and never rewrites a past entry. Customer
    identity (client name, address, GSTIN, line items) is deliberately
    excluded from the log by _NEVER_AUDIT, because the log is permanent.
    """
    from agent_core.portal.config import DEFAULT_PATHS
    from agent_core.portal.linking import awarded_for_offer

    key = (offer_no or "").strip()
    if not key:
        raise HTTPException(status_code=400, detail="An offer number is required to edit an awarded entry.")

    existing = awarded_for_offer(key, DEFAULT_PATHS)
    if existing is None:
        raise HTTPException(
            status_code=404,
            detail=f"No awarded entry exists for offer number {key}. Use Save to create one.",
        )

    body = entry.model_dump(exclude_none=True)
    for server_only in ("acting_role", "actor", "confirm_replace"):
        body.pop(server_only, None)

    # The number itself identifies the record and its links to the
    # quotation and any invoices raised against it. Renaming it here
    # would silently break that chain, so an edit may change anything
    # EXCEPT the key; a genuine re-number is a replace, not an edit.
    body.pop("offer_no", None)

    try:
        saved = _awarded_store().update(key, body, role=entry.acting_role, actor=entry.actor)
    except Exception as exc:
        raise _as_http_error(exc) from exc

    # Deliberately NOT re-pushing "Awarded" onto the linked quotation:
    # it was already set when the entry was created, and an edit is not
    # a new award. Re-running it would add a pointless second status
    # entry to that quotation's own history.
    invalidate("tender:")
    return {"status": "ok", "offer_no": saved.get("offer_no"), "updated": True}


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
