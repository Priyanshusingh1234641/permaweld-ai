import json
import os
from datetime import datetime

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.quotation_pdf import generate_quotation_pdf

router = APIRouter()

QUOTE_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai\data\quotations"
COUNTER_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\quote_counter.json"
QUOTE_LOG = os.path.join(QUOTE_DIR, "quote_log.json")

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
def history():
    return {"quotes": list(reversed(_load_log()))}


@router.get("/intelligence-summary")
def intelligence_summary():
    """Smart Features Phase 5 — management-friendly quotation summary.
    Reuses _load_log() (the exact same data GET /history already serves) —
    no second quotation store, no invented status. "Draft" quotations are
    explicitly DATA_NOT_AVAILABLE: this system only ever logs a quotation
    AFTER its PDF has been generated (see POST /generate below) — there is
    no separate draft-save step anywhere in this codebase, so presenting a
    "draft count" would be fabricated. Possible-duplicate groups reuse the
    identical (client, date) grouping check.py's own check-duplicate/
    quotation endpoint uses — one rule, not duplicated."""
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

    return {
        "total_quotations": total,
        "recent_quotations": recent_quotations,
        "draft_quotations": {
            "status": "DATA_NOT_AVAILABLE",
            "reason": "This system has no draft-save step — a quotation is only logged after its PDF is generated.",
        },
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


@router.post("/generate")
def generate(body: QuotationRequest):
    if not body.client.name:
        raise HTTPException(status_code=400, detail="Client name is required")
    if not body.items or all(i.qty * i.rate <= 0 for i in body.items):
        raise HTTPException(status_code=400, detail="Add at least one item with price")

    quote_no = _peek_quote_no()
    quote_date = datetime.now()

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
    if is_igst:
        gst_amt = sub_final * 0.18
    else:
        gst_amt = sub_final * 0.09 * 2
    grand = round(sub_final + gst_amt)

    pdf_bytes = generate_quotation_pdf({
        "quote_no": quote_no,
        "quote_date": quote_date.strftime("%d/%m/%Y"),
        "items": final_items,
        "client": body.client.model_dump(),
        "terms": body.terms,
        "scope": body.scope,
    })

    os.makedirs(QUOTE_DIR, exist_ok=True)
    safe = body.client.name[:20].replace(" ", "_")
    fname = f"Quotation_{quote_no.replace('/', '_')}_{safe}.pdf"
    fpath = os.path.join(QUOTE_DIR, fname)
    with open(fpath, "wb") as f:
        f.write(pdf_bytes)

    log = _load_log()
    log.append({
        "quote_no": quote_no,
        "date": quote_date.strftime("%Y-%m-%d"),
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
        "file": fname,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "saved_by": body.saved_by,
    })
    _save_log(log)
    _commit_quote_no()

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{fname}"',
            "X-Quote-No": quote_no,
            "X-Grand-Total": str(grand),
        },
    )


@router.get("/download/{quote_no:path}")
def download(quote_no: str):
    log = _load_log()
    entry = next((q for q in log if q.get("quote_no") == quote_no), None)
    if not entry:
        raise HTTPException(status_code=404, detail="Quote not found")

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


@router.delete("/{quote_no:path}")
def delete(quote_no: str):
    log = _load_log()
    entry = next((q for q in log if q.get("quote_no") == quote_no), None)
    if not entry:
        raise HTTPException(status_code=404, detail="Quote not found")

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

    quotation_request = QuotationRequest(
        client=body.client, items=items, terms=body.terms, scope=body.scope,
        add_pf=body.add_pf, saved_by=body.decided_by or "md",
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
