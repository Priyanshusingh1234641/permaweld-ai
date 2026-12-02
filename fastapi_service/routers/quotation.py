import json
import os
import re
import shutil
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.quotation_pdf import generate_quotation_pdf

router = APIRouter()

QUOTE_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai\data\quotations"
COUNTER_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\quote_counter.json"
QUOTE_LOG = os.path.join(QUOTE_DIR, "quote_log.json")

STATUS_DRAFT = "draft"
STATUS_FINAL = "final"

QUOTE_TERMS_DEFAULT = [
    "Price: FOR To Your Works",
    "Tax: GST Extra @18% & HSN Code: 34031900",
    "Delivery: Within 20 days.",
    "Payment Terms: 100% payment within 30 Days",
    "Discount: Not Applicable",
    "Packing & Forwarding Charge: Extra @ 2%",
    "Insurance to our account.",
    "Prices are valid for 30 days.",
    "Our Tin No. 29900405656 & GST No. 29AADCP6488R1Z9",
]


def _peek_quote_no() -> str:
    try:
        if os.path.exists(COUNTER_FILE):
            with open(COUNTER_FILE, encoding="utf-8") as f:
                num = json.load(f).get("last_num", 168) + 1
        else:
            num = 169
        return f"Q-{num}/{datetime.now().strftime('%m/%Y')}"
    except Exception:
        return f"Q-169/{datetime.now().strftime('%m/%Y')}"


def _commit_quote_no() -> str:
    try:
        if os.path.exists(COUNTER_FILE):
            with open(COUNTER_FILE, encoding="utf-8") as f:
                num = json.load(f).get("last_num", 168) + 1
        else:
            num = 169
        with open(COUNTER_FILE, "w", encoding="utf-8") as f:
            json.dump({"last_num": num}, f)
        return f"Q-{num}/{datetime.now().strftime('%m/%Y')}"
    except Exception:
        return f"Q-169/{datetime.now().strftime('%m/%Y')}"


def _load_log() -> list:
    if os.path.exists(QUOTE_LOG):
        try:
            with open(QUOTE_LOG, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def _save_log(log: list):
    os.makedirs(QUOTE_DIR, exist_ok=True)
    with open(QUOTE_LOG, "w", encoding="utf-8") as f:
        json.dump(log, f, indent=2)


@router.get("/next-number")
def next_number():
    return {"quote_no": _peek_quote_no(), "defaults": {"terms": QUOTE_TERMS_DEFAULT}}


@router.get("/history")
def history(role: str = Query(default="")):
    """`role` is the real session role, forwarded by
    server/src/routes/quotation.routes.ts from the authenticated request
    (never client-supplied) — "" or "md" returns everything, any other
    role returns only that desk's own saved_by entries. Enforced here
    (not just filtered client-side) so this is the one real authority on
    who can see what, same as the ownership check every mutating
    endpoint below shares."""
    log = _load_log()
    if role and role != "md":
        log = [q for q in log if q.get("saved_by") == role]
    return {"quotes": list(reversed(log))}


@router.get("/intelligence-summary")
def intelligence_summary():
    """Smart Features Phase 5 — management-friendly quotation summary.
    Reuses _load_log() (the exact same data GET /history already serves) —
    no second quotation store, no invented status. Deliberately NOT
    role-filtered like /history: this is a business-wide duplicate-quote
    signal meant to catch cross-desk duplicates while anyone is entering a
    new quote, not a per-desk "my quotations" view."""
    log = _load_log()
    total = len(log)

    recent = sorted(log, key=lambda q: q.get("created_at", ""), reverse=True)[:5]
    recent_quotations = [
        {"quote_no": q.get("quote_no"), "client": q.get("client_name", q.get("client", "")), "date": q.get("date"), "grand_total": q.get("grand_total")}
        for q in recent
    ]

    groups: dict[tuple[str, str], list[str]] = {}
    for q in log:
        key = (str(q.get("client_name", q.get("client", ""))).strip().lower(), str(q.get("date", "")))
        groups.setdefault(key, []).append(q.get("quote_no", "?"))
    duplicate_groups = [
        {"client": client, "date": date, "quote_nos": quote_nos, "count": len(quote_nos)}
        for (client, date), quote_nos in groups.items()
        if len(quote_nos) > 1 and client
    ]

    draft_count = sum(1 for q in log if q.get("status") == STATUS_DRAFT)

    return {
        "total_quotations": total,
        "recent_quotations": recent_quotations,
        "draft_quotations": {"count": draft_count},
        "possible_duplicates": {"count": len(duplicate_groups), "groups": duplicate_groups},
        "data_source": "quote_log.json (the same data GET /quotation/history serves)",
    }


class QuoteItem(BaseModel):
    sn_no: str = ""
    product: str = ""
    description: str = ""
    qty: float = 1
    uom: str = "NOS"
    hsn: str = ""
    rate: float = 0


class ClientInfo(BaseModel):
    name: str
    address: str = ""
    city: str = ""
    state: str = "Karnataka"
    pincode: str = ""
    gstin: str = ""
    state_code: str = ""


class QuotationRequest(BaseModel):
    category: str = "Product"  # "Product" or "Service"
    client: ClientInfo
    items: list[QuoteItem]
    add_pf: bool = False
    terms: list[str] = QUOTE_TERMS_DEFAULT
    scope: str = ""
    saved_by: str = ""


class QuotationActionRequest(QuotationRequest):
    """Adds the two Express-injected, server-side-only identity fields
    every mutating endpoint below needs: `acting_role` for the ownership
    check (desk1/desk2 may only touch their own quotations; md always
    may) and `actor` for the audit log entry. Both are always stamped by
    quotation.routes.ts from the real authenticated session — never
    trusted from the original HTTP client, same rule as saved_by."""
    acting_role: str = ""
    actor: str = ""


def _require_ownership(existing: dict, acting_role: str) -> None:
    if acting_role == "md":
        return
    owner = existing.get("saved_by") or ""
    if not owner:
        raise HTTPException(status_code=403, detail="This quotation has no recorded owner — only md can view or edit it")
    if owner != acting_role:
        raise HTTPException(status_code=403, detail="You can only view or edit your own quotations")


def _calc_totals(body: "QuotationRequest"):
    final_items = [i.model_dump() for i in body.items]
    subtotal = sum(i.qty * i.rate for i in body.items)
    pf_amt = subtotal * 0.02 if body.add_pf else 0
    if body.add_pf:
        final_items.append({
            "sn_no": "P-0000056", "product": "P&F/Freight Charges",
            "description": "Freight Charges", "qty": 1.0, "uom": "PACK",
            "hsn": "998549", "rate": round(pf_amt, 2),
        })
    sub_final = subtotal + pf_amt

    is_igst = body.client.state.strip().lower() != "karnataka"
    gst_amt = sub_final * 0.18 if is_igst else sub_final * 0.09 * 2
    grand = round(sub_final + gst_amt)
    return final_items, is_igst, gst_amt, grand, sub_final


def _calc_and_render(quote_no: str, quote_date: datetime, body: "QuotationRequest"):
    """Shared by generate() and update() — one real GST/PDF calculation
    path, never a second copy that could silently drift."""
    final_items, is_igst, gst_amt, grand, sub_final = _calc_totals(body)
    pdf_bytes = generate_quotation_pdf({
        "quote_no": quote_no,
        "quote_date": quote_date.strftime("%d/%m/%Y"),
        "items": final_items,
        "client": body.client.model_dump(),
        "terms": body.terms,
        "scope": body.scope,
    })
    return pdf_bytes, final_items, is_igst, gst_amt, grand, sub_final


def _content_fields(body: "QuotationRequest", final_items, is_igst, gst_amt, grand, sub_final) -> dict:
    """The quotation's own content — never saved_by/status/file/pdf_version,
    which each caller below sets explicitly for its own operation."""
    return {
        "category": body.category,
        "client": body.client.name,
        "client_name": body.client.name,
        "client_addr": body.client.address,
        "client_city": body.client.city,
        "client_state": body.client.state,
        "client_pin": body.client.pincode,
        "client_gstin": body.client.gstin,
        "client_state_code": body.client.state_code,
        "state": body.client.state,
        "items": final_items,
        "is_igst": is_igst,
        "add_pf": body.add_pf,
        "subtotal": float(sub_final),
        "gst_amt": float(gst_amt),
        "grand_total": int(grand),
        "terms": body.terms,
        "scope": body.scope,
    }


_CHANGED_FIELD_CHECKS = (
    ("category", "category"),
    ("items", "items"),
    ("add_pf", "add_pf"),
    ("terms", "terms"),
    ("scope", "scope"),
    ("client_state", "state"),
)


def _changed_field_names(existing: dict | None, new_fields: dict) -> list[str]:
    """Names only — the audit log must never carry customer identity or
    full line-item content (see _audit below), only WHICH field groups
    changed."""
    if existing is None:
        return []
    return [label for key, label in _CHANGED_FIELD_CHECKS if existing.get(key) != new_fields.get(key)]


def _audit(action: str, quote_no: str, actor: str, *, status: str, pdf_version: int, changed_fields: list[str], old_grand_total, new_grand_total) -> None:
    from agent_core.integrations.audit_log import record_decision

    record_decision(
        "quotation", quote_no, action, actor or "unknown",
        extra={
            "status": status,
            "pdf_version": pdf_version,
            "changed_fields": changed_fields,
            "old_grand_total": old_grand_total,
            "new_grand_total": new_grand_total,
        },
    )


@router.post("/generate")
def generate(body: QuotationActionRequest):
    """Create a new quotation AND generate its PDF in one step — status
    "final" from the start. See POST /save for the no-PDF "draft" path."""
    if not body.client.name:
        raise HTTPException(status_code=400, detail="Client name is required")
    if not body.items or all(i.qty * i.rate <= 0 for i in body.items):
        raise HTTPException(status_code=400, detail="Add at least one item with price")

    quote_no = _peek_quote_no()
    quote_date = datetime.now()

    pdf_bytes, final_items, is_igst, gst_amt, grand, sub_final = _calc_and_render(quote_no, quote_date, body)

    os.makedirs(QUOTE_DIR, exist_ok=True)
    safe = body.client.name[:20].replace(" ", "_")
    fname = f"Quotation_{quote_no.replace('/', '_')}_{safe}.pdf"
    fpath = os.path.join(QUOTE_DIR, fname)
    with open(fpath, "wb") as f:
        f.write(pdf_bytes)

    content = _content_fields(body, final_items, is_igst, gst_amt, grand, sub_final)
    log = _load_log()
    log.append({
        "quote_no": quote_no,
        "date": quote_date.strftime("%Y-%m-%d"),
        **content,
        "status": STATUS_FINAL,
        "file": fname,
        "pdf_version": 1,
        "created_at": quote_date.strftime("%Y-%m-%d %H:%M"),
        "saved_by": body.saved_by,
        "last_edited_by": body.actor or body.saved_by,
    })
    _save_log(log)
    _commit_quote_no()

    _audit("pdf_generated", quote_no, body.actor, status=STATUS_FINAL, pdf_version=1, changed_fields=[], old_grand_total=None, new_grand_total=int(grand))

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{fname}"',
            "X-Quote-No": quote_no,
            "X-Grand-Total": str(grand),
            "X-Pdf-Version": "1",
        },
    )


@router.post("/save")
def save_new(body: QuotationActionRequest):
    """Create a new quotation WITHOUT a PDF — status "draft". Deliberately
    more lenient than /generate: a draft is allowed to have no priced
    items yet (it's a work-in-progress save, not a document being
    issued) — only a real client name is required."""
    if not body.client.name:
        raise HTTPException(status_code=400, detail="Client name is required")

    quote_no = _commit_quote_no()
    quote_date = datetime.now()
    final_items, is_igst, gst_amt, grand, sub_final = _calc_totals(body)
    content = _content_fields(body, final_items, is_igst, gst_amt, grand, sub_final)

    log = _load_log()
    log.append({
        "quote_no": quote_no,
        "date": quote_date.strftime("%Y-%m-%d"),
        **content,
        "status": STATUS_DRAFT,
        "file": "",
        "pdf_version": 0,
        "created_at": quote_date.strftime("%Y-%m-%d %H:%M"),
        "saved_by": body.saved_by,
        "last_edited_by": body.actor or body.saved_by,
    })
    _save_log(log)

    _audit("created", quote_no, body.actor, status=STATUS_DRAFT, pdf_version=0, changed_fields=[], old_grand_total=None, new_grand_total=int(grand))

    return {"quote_no": quote_no, "status": STATUS_DRAFT, "grand_total": int(grand)}


@router.put("/{quote_no:path}/save")
def save_existing(quote_no: str, body: QuotationActionRequest):
    """Edit an existing quotation's content WITHOUT touching its PDF —
    same quote_no, never a new entry. Registered ABOVE PUT /{quote_no}
    below: FastAPI's `:path` converter matches slashes too, so the more
    specific "/save" suffix route must be tried first or it would never
    be reached."""
    if not body.client.name:
        raise HTTPException(status_code=400, detail="Client name is required")

    log = _load_log()
    idx = next((i for i, q in enumerate(log) if q.get("quote_no") == quote_no), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Quote not found")
    existing = log[idx]
    _require_ownership(existing, body.acting_role)

    final_items, is_igst, gst_amt, grand, sub_final = _calc_totals(body)
    content = _content_fields(body, final_items, is_igst, gst_amt, grand, sub_final)
    changed = _changed_field_names(existing, content)

    log[idx] = {
        **existing,
        **content,
        # A content save without a fresh PDF never claims "final" — the
        # on-disk PDF (if any) no longer reflects this saved content.
        "status": STATUS_DRAFT,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        # Ownership never changes on an edit — only who most recently
        # touched it does.
        "saved_by": existing.get("saved_by", ""),
        "last_edited_by": body.actor or existing.get("last_edited_by", ""),
    }
    _save_log(log)

    _audit("saved", quote_no, body.actor, status=STATUS_DRAFT, pdf_version=int(existing.get("pdf_version", 0)), changed_fields=changed, old_grand_total=existing.get("grand_total"), new_grand_total=int(grand))

    return {"quote_no": quote_no, "status": STATUS_DRAFT, "grand_total": int(grand)}


@router.get("/download/{quote_no:path}")
def download(quote_no: str, role: str = Query(default="")):
    log = _load_log()
    entry = next((q for q in log if q.get("quote_no") == quote_no), None)
    if not entry:
        raise HTTPException(status_code=404, detail="Quote not found")
    _require_ownership(entry, role)
    if not entry.get("file"):
        raise HTTPException(status_code=404, detail="This quotation is still a draft — no PDF has been generated yet")

    pdf_bytes = generate_quotation_pdf({
        "quote_no": entry["quote_no"],
        "quote_date": datetime.strptime(entry["date"], "%Y-%m-%d").strftime("%d/%m/%Y"),
        "items": entry["items"],
        "client": {
            "name": entry.get("client_name", ""), "address": entry.get("client_addr", ""),
            "city": entry.get("client_city", ""), "state": entry.get("client_state", ""),
            "pincode": entry.get("client_pin", ""), "gstin": entry.get("client_gstin", ""),
            "state_code": entry.get("client_state_code", ""),
        },
        "terms": entry.get("terms", QUOTE_TERMS_DEFAULT),
        "scope": entry.get("scope", ""),
    })
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{entry["file"]}"'},
    )


@router.put("/{quote_no:path}")
def update(quote_no: str, body: QuotationActionRequest):
    """Edit an existing quotation AND (re)generate its PDF — status
    becomes/stays "final", same quote_no, no counter increment, no new
    quote_log.json entry. Before overwriting a live PDF that already
    exists, the file being replaced is kept forever as a numbered backup
    (_v1, _v2, …) — see the versioning block below."""
    if not body.client.name:
        raise HTTPException(status_code=400, detail="Client name is required")
    if not body.items or all(i.qty * i.rate <= 0 for i in body.items):
        raise HTTPException(status_code=400, detail="Add at least one item with price")

    log = _load_log()
    idx = next((i for i, q in enumerate(log) if q.get("quote_no") == quote_no), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Quote not found")
    existing = log[idx]
    _require_ownership(existing, body.acting_role)

    # The printed quote date stays whatever it originally was — editing a
    # quote fixes its content, it doesn't re-issue it on today's date.
    quote_date_str = existing.get("date") or datetime.now().strftime("%Y-%m-%d")
    quote_date = datetime.strptime(quote_date_str, "%Y-%m-%d")
    pdf_bytes, final_items, is_igst, gst_amt, grand, sub_final = _calc_and_render(quote_no, quote_date, body)
    content = _content_fields(body, final_items, is_igst, gst_amt, grand, sub_final)
    changed = _changed_field_names(existing, content)

    os.makedirs(QUOTE_DIR, exist_ok=True)
    safe = body.client.name[:20].replace(" ", "_")
    fname = f"Quotation_{quote_no.replace('/', '_')}_{safe}.pdf"
    old_file = existing.get("file", "")
    old_version = int(existing.get("pdf_version", 0))
    if old_file:
        old_fpath = os.path.join(QUOTE_DIR, old_file)
        if os.path.exists(old_fpath):
            # Keep the file being superseded forever, labeled with the
            # version it WAS (v0 for a pre-versioning legacy file) — the
            # log entry's own "file" always points at the new live copy.
            backup_name = re.sub(r"\.pdf$", f"_v{old_version}.pdf", old_file, flags=re.IGNORECASE)
            shutil.copy2(old_fpath, os.path.join(QUOTE_DIR, backup_name))
            if fname != old_file:
                os.remove(old_fpath)
    fpath = os.path.join(QUOTE_DIR, fname)
    with open(fpath, "wb") as f:
        f.write(pdf_bytes)
    new_version = old_version + 1

    log[idx] = {
        **existing,
        **content,
        "status": STATUS_FINAL,
        "file": fname,
        "pdf_version": new_version,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "saved_by": existing.get("saved_by", ""),
        "last_edited_by": body.actor or existing.get("last_edited_by", ""),
    }
    _save_log(log)

    _audit("updated", quote_no, body.actor, status=STATUS_FINAL, pdf_version=new_version, changed_fields=changed, old_grand_total=existing.get("grand_total"), new_grand_total=int(grand))

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{fname}"',
            "X-Quote-No": quote_no,
            "X-Grand-Total": str(grand),
            "X-Pdf-Version": str(new_version),
        },
    )


@router.delete("/{quote_no:path}")
def delete(quote_no: str, role: str = Query(default="")):
    log = _load_log()
    entry = next((q for q in log if q.get("quote_no") == quote_no), None)
    if not entry:
        raise HTTPException(status_code=404, detail="Quote not found")
    _require_ownership(entry, role)

    fpath = os.path.join(QUOTE_DIR, entry.get("file", ""))
    if os.path.exists(fpath):
        os.remove(fpath)

    log = [q for q in log if q.get("quote_no") != quote_no]
    _save_log(log)
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Smart RFQ Quote Agent — MASTER TASK v4, Phase 1. Real logic lives in
# agent_core.quotation.rfq_agent (framework-agnostic, independently
# testable) + rfq_draft_store.py (persistence). Finalizing an approved
# draft reuses THIS FILE's own generate() function directly (plain
# function call, not a second HTTP round trip) — one real PDF-generation
# code path, never a duplicate. "MD approves" is this phase's own
# simpler draft-status mechanism (Phase 7's own explicit scope is
# migrating this into the unified Approval Engine).
# ---------------------------------------------------------------------------

class RfqDraftRequest(BaseModel):
    role: str = "md"
    rfq_text: str
    created_by: str = ""


@router.post("/rfq/draft")
def create_rfq_draft(body: RfqDraftRequest):
    from agent_core.quotation.rfq_agent import build_rfq_draft
    from agent_core.quotation.rfq_draft_store import get_rfq_draft_store

    draft = build_rfq_draft(body.rfq_text, role=body.role)
    if draft.get("status") != "OK":
        raise HTTPException(status_code=400, detail=draft.get("reason", "could not build RFQ draft"))
    return get_rfq_draft_store().save_draft(draft, body.rfq_text, created_by=body.created_by or body.role)


@router.get("/rfq/drafts")
def list_rfq_drafts(status: str | None = None):
    from agent_core.quotation.rfq_draft_store import get_rfq_draft_store

    return {"drafts": get_rfq_draft_store().list_all(status=status)}


@router.get("/rfq/drafts/{draft_id}")
def get_rfq_draft(draft_id: str):
    from agent_core.quotation.rfq_draft_store import get_rfq_draft_store

    record = get_rfq_draft_store().get(draft_id)
    if record is None:
        raise HTTPException(status_code=404, detail="No such RFQ draft")
    return record


class RfqDecisionRequest(BaseModel):
    role: str = "md"
    decided_by: str = ""
    client: ClientInfo | None = None
    # description_raw -> final rate, for any line the draft itself could
    # not price — MD's own real decision, never a value this system
    # invents or auto-fills.
    overrides: dict[str, float] = {}
    terms: list[str] = QUOTE_TERMS_DEFAULT
    scope: str = ""
    add_pf: bool = False
    # MASTER TASK v4, Phase 7 — the unified /approvals page's own
    # "approve/reject + reason" requirement; optional so every existing
    # caller that omits it keeps working unchanged.
    reason: str | None = None


@router.post("/rfq/drafts/{draft_id}/approve")
def approve_rfq_draft(draft_id: str, body: RfqDecisionRequest):
    if body.role != "md":
        raise HTTPException(status_code=403, detail="only md can approve an RFQ draft")
    from agent_core.quotation.rfq_draft_store import STATUS_APPROVED, get_rfq_draft_store

    store = get_rfq_draft_store()
    record = store.get(draft_id)
    if record is None:
        raise HTTPException(status_code=404, detail="No such RFQ draft")
    if record["status"] != "draft":
        raise HTTPException(status_code=409, detail=f"draft already {record['status']}")
    if body.client is None:
        raise HTTPException(status_code=400, detail="client details are required to finalize a quotation")

    items: list[QuoteItem] = []
    for line in record["draft"]["line_items"]:
        rate = body.overrides.get(line["description_raw"], line["rate"])
        if rate is None:
            raise HTTPException(
                status_code=400,
                detail=f"line '{line['description_raw']}' still has no price — provide an override to approve",
            )
        items.append(QuoteItem(
            product=line["tally_item_name"] or line["description_raw"],
            description=line["description_raw"],
            qty=line["qty"],
            uom=(line.get("unit") or "NOS"),
            rate=rate,
        ))

    quotation_request = QuotationActionRequest(
        client=body.client, items=items, terms=body.terms, scope=body.scope,
        add_pf=body.add_pf, saved_by=body.decided_by or "md",
        acting_role="md", actor=body.decided_by or "md",
    )
    pdf_response = generate(quotation_request)  # the SAME /generate logic, called directly — no duplicate
    quote_no = pdf_response.headers["X-Quote-No"]
    store.decide(draft_id, STATUS_APPROVED, decided_by=body.decided_by or "md", quote_no=quote_no)

    from agent_core.integrations.audit_log import record_decision

    record_decision("rfq", draft_id, "approved", body.decided_by or "md", reason=body.reason, extra={"quote_no": quote_no})
    return pdf_response


@router.post("/rfq/drafts/{draft_id}/reject")
def reject_rfq_draft(draft_id: str, body: RfqDecisionRequest):
    if body.role != "md":
        raise HTTPException(status_code=403, detail="only md can reject an RFQ draft")
    from agent_core.quotation.rfq_draft_store import STATUS_REJECTED, get_rfq_draft_store

    store = get_rfq_draft_store()
    record = store.get(draft_id)
    if record is None:
        raise HTTPException(status_code=404, detail="No such RFQ draft")
    if record["status"] != "draft":
        raise HTTPException(status_code=409, detail=f"draft already {record['status']}")
    decided = store.decide(draft_id, STATUS_REJECTED, decided_by=body.decided_by or "md")

    from agent_core.integrations.audit_log import record_decision

    record_decision("rfq", draft_id, "rejected", body.decided_by or "md", reason=body.reason)
    return decided
