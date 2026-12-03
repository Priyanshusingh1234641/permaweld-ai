"""Sales Invoices — Mani's 21 May 2026 "Portal Upgradation" email, PART 4.

Reworked 2026-12-03 onto agent_core.portal. What this replaces:

  - GST was always applied, with no "Apply GST" toggle, and the split came
    from modules_data.calculate_gst()'s own hand-rolled maths with no
    rounding — so an invoice total could be a raw float like 2949.9999997.
  - No amount in words, no HSN/SAC per line, no address, no state code, no
    GSTIN, no P.O. date, no Type of Supply, no link to the Awarded entry,
    no payment status.
  - No owner on the record and no audit entry at all.

Stock deduction is OFF by default as of the same-day urgent fix below —
see agent_core.portal.stock_deduction_gate. Tally is the real source of
truth for stock, and these same invoices are also entered in Tally, so
deducting here as well double-counts every real dispatch. Checked on
inspection: the feature had never actually fired on a real invoice (0
entries in data/stock_transactions.json are marked `auto_deducted`,
confirmed independently by agent_core/data_accuracy/service.py's own
`check_dispatch_invoice_risk()` audit) — so there was no real data to
reverse, but the live code path would have double-counted the next real
save, hence disabling it now rather than waiting for that to happen.
Flipping PORTAL_STOCK_DEDUCTION_ENABLED=true restores the old behaviour;
the duplicate-overwrite guard below is unchanged either way (a confirmed
overwrite never re-deducts, regardless of the flag).
"""
import json
import os
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import invalidate

router = APIRouter()

STOCK_TRANSACTIONS_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock_transactions.json"

PAYMENT_UNPAID = "Unpaid"
PAYMENT_PARTLY = "Partly paid"
PAYMENT_PAID = "Paid"
PAYMENT_STATUSES = (PAYMENT_UNPAID, PAYMENT_PARTLY, PAYMENT_PAID)


class InvoiceItem(BaseModel):
    desc: str
    # Optional per Mani's email ("HSN/SAC (optional)").
    hsn: str = ""
    qty: float
    unit: str = "Nos"
    rate: float


class InvoiceRequest(BaseModel):
    invoice_no: str = ""
    invoice_date: str
    client_name: str
    address: str = ""
    city: str = ""
    pincode: str = ""
    state: str = "Karnataka"
    state_code: str = ""
    client_gstin: str = ""
    po_no: str = ""
    po_date: str = ""
    type_of_supply: str = ""
    # Links the invoice back to the Awarded entry (and through it to the
    # quotation), which is what makes the chain view work.
    offer_no: str = ""
    items: list[InvoiceItem]
    # "Apply GST" toggle, default ON (Mani's email).
    apply_gst: bool = True
    gst_rate: float = 18.0
    payment_status: str = PAYMENT_UNPAID
    paid_amount: float = 0.0
    paid_date: str = ""
    # MASTER TASK v3, Part 7 — duplicate-invoice / double-stock-deduction
    # fix. False (the default) means "reject a real duplicate invoice_no,
    # never silently overwrite + re-deduct" — the human must explicitly
    # resubmit with this set True to confirm an intentional overwrite.
    confirm_duplicate: bool = False
    # Express stamps these from the real session — never client-supplied.
    acting_role: str = ""
    actor: str = ""


def _store():
    from agent_core.portal import MODULE_SALES, PortalStore
    from agent_core.portal.config import DEFAULT_PATHS

    return PortalStore(
        str(DEFAULT_PATHS.sales_invoices), module=MODULE_SALES, key_field="invoice_no", label="Invoice number"
    )


def _as_http_error(exc: Exception) -> HTTPException:
    """Keep the portal layer's plain-English messages — they are written to
    be shown to the user as-is."""
    from agent_core.portal import DuplicateKeyError, InvalidGstinError, InvalidGstRateError, PortalPermissionError
    from agent_core.portal.store import RecordNotFoundError

    if isinstance(exc, PortalPermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, DuplicateKeyError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, RecordNotFoundError):
        return HTTPException(status_code=404, detail=str(exc).strip("'"))
    if isinstance(exc, (InvalidGstinError, InvalidGstRateError)):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


def _visible(rows: list[dict], role: str) -> list[dict]:
    """Retired scoping for desk2 as of the 2026-12-03 final matrix — desk2
    now has full WRITE on Sales (same as desk1), so every role that can
    read this module sees the whole list. Kept as a named passthrough
    (rather than inlining `rows` at each call site) so a future narrower
    role can be scoped here again without touching every caller."""
    return rows


@router.get("/meta")
def meta():
    """Everything the invoice form's dropdowns need, so none of it is
    hard-coded in the frontend."""
    from agent_core.portal import DEFAULT_GST_RATE, GST_RATES, GST_STATE_CODES, INDIAN_STATES

    return {
        "states": INDIAN_STATES,
        "state_codes": {name: code for code, name in GST_STATE_CODES.items()},
        "gst_rates": GST_RATES,
        "default_gst_rate": DEFAULT_GST_RATE,
        "payment_statuses": list(PAYMENT_STATUSES),
        "today": datetime.now().strftime("%Y-%m-%d"),
    }


@router.get("/next-number")
def next_number():
    from modules_data import get_next_invoice_no

    return {"invoice_no": get_next_invoice_no()}


@router.get("/awarded")
def awarded(role: str = Query(default="desk1")):
    """The searchable "pick an Awarded entry" list. Carries the client
    details the invoice auto-fills, plus how much has already been invoiced
    against that award so Lijo can see what is left."""
    from agent_core.portal import MODULE_AWARDED, require_read, state_code_for
    from agent_core.portal.config import DEFAULT_PATHS
    from agent_core.portal.linking import all_awarded, find_offer, invoices_for_offer
    from agent_core.portal.money import money2

    try:
        require_read(MODULE_AWARDED, role)
    except Exception as exc:
        raise _as_http_error(exc) from exc

    rows = []
    for a in all_awarded(DEFAULT_PATHS):
        offer_no = str(a.get("offer_no") or "").strip()
        source = find_offer(offer_no, DEFAULT_PATHS) or {}
        state = str(a.get("state") or source.get("state") or "").strip()
        already = invoices_for_offer(offer_no, DEFAULT_PATHS)
        rows.append({
            **a,
            "offer_no": offer_no,
            "client_name": str(a.get("client_name") or source.get("client_name") or "").strip(),
            "address": str(a.get("address") or source.get("address") or "").strip(),
            "city": str(a.get("city") or source.get("city") or "").strip(),
            "state": state,
            "state_code": str(a.get("state_code") or "") or state_code_for(state),
            "client_gstin": str(a.get("client_gstin") or source.get("gstin") or "").strip(),
            "category": str(a.get("category") or source.get("category") or "Product").strip(),
            "type_of_supply": str(a.get("product_type") or a.get("type_of_audit") or a.get("service_type") or "").strip(),
            "awarded_value": money2(a.get("awarded_value") or 0),
            "invoiced_count": len(already),
            "invoiced_total": money2(sum(money2(i.get("grand_total") or 0) for i in already)),
        })
    rows.sort(key=lambda r: (r.get("po_date") or "", r.get("offer_no") or ""), reverse=True)
    return {"rows": rows}


@router.get("")
def list_invoices(role: str = Query(default="desk1")):
    try:
        rows = _store().all_records(role)
    except Exception as exc:
        raise _as_http_error(exc) from exc
    return {"invoices": list(reversed(_visible(rows, role)))}


@router.get("/{invoice_no:path}")
def get_invoice(invoice_no: str, role: str = Query(default="desk1")):
    try:
        return _store().get(invoice_no, role)
    except Exception as exc:
        raise _as_http_error(exc) from exc


def _deduct_stock(items: list[InvoiceItem], invoice_no: str, invoice_date: str, client_name: str):
    from utils.stock_loader import update_stock_dispatch

    log = []
    if os.path.exists(STOCK_TRANSACTIONS_FILE):
        try:
            with open(STOCK_TRANSACTIONS_FILE, encoding="utf-8") as f:
                log = json.load(f)
        except Exception:
            log = []

    for item in items:
        if item.qty <= 0:
            continue
        update_stock_dispatch(item.desc, item.qty, invoice_no)
        log.append({
            "type": "OUT", "date": invoice_date, "product_name": item.desc, "category": "Auto",
            "quantity": float(item.qty), "unit": item.unit, "client": client_name,
            "invoice_no": invoice_no, "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "auto_deducted": True,
        })

    with open(STOCK_TRANSACTIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(log, f, indent=2)


def _build_record(body: InvoiceRequest, invoice_no: str) -> tuple[dict, str | None]:
    """The invoice's own content, with every total recomputed here. A
    client-sent total is never trusted — that is how an invoice ends up not
    adding up."""
    from agent_core.portal import compute_totals, state_code_for, validate_gstin

    gstin, gstin_warning = validate_gstin(body.client_gstin, state=body.state)

    totals = compute_totals(
        [i.model_dump() for i in body.items],
        state=body.state,
        apply_gst=body.apply_gst,
        gst_rate=body.gst_rate,
    )

    if body.payment_status not in PAYMENT_STATUSES:
        raise ValueError(f"Payment status must be one of {', '.join(PAYMENT_STATUSES)}")

    record = {
        "invoice_no": invoice_no,
        "invoice_date": body.invoice_date,
        "client_name": body.client_name,
        "address": body.address,
        "city": body.city,
        "pincode": body.pincode,
        "state": body.state,
        # Derived, so it can never disagree with the state it was saved under.
        "state_code": state_code_for(body.state) or body.state_code,
        "client_gstin": gstin,
        "po_no": body.po_no,
        "po_date": body.po_date,
        "type_of_supply": body.type_of_supply,
        "offer_no": body.offer_no,
        "items": totals["items"],
        "apply_gst": totals["apply_gst"],
        "gst_rate": totals["gst_rate"],
        "gst_type": totals["gst_type"],
        "subtotal": totals["subtotal"],
        "cgst_rate": totals["cgst_rate"],
        "cgst_amount": totals["cgst_amount"],
        "sgst_rate": totals["sgst_rate"],
        "sgst_amount": totals["sgst_amount"],
        "igst_rate": totals["igst_rate"],
        "igst_amount": totals["igst_amount"],
        "gst_amount": totals["gst_amount"],
        "grand_total": totals["grand_total"],
        "grand_total_in_words": totals["grand_total_in_words"],
        "payment_status": body.payment_status,
        "paid_amount": body.paid_amount,
        "paid_date": body.paid_date,
    }
    return record, gstin_warning


@router.post("")
def create_invoice(body: InvoiceRequest):
    from modules_data import get_next_invoice_no

    if not body.client_name or not body.items:
        raise HTTPException(status_code=400, detail="Client name and at least one item are required")

    subtotal_check = sum((i.qty or 0) * (i.rate or 0) for i in body.items)
    if subtotal_check <= 0:
        raise HTTPException(status_code=400, detail="Items must have quantity and price greater than zero")

    invoice_no = (body.invoice_no or "").strip() or get_next_invoice_no()
    store = _store()

    try:
        record, gstin_warning = _build_record(body, invoice_no)
    except Exception as exc:
        raise _as_http_error(exc) from exc

    existing = store.find(invoice_no)
    if existing is not None and not body.confirm_duplicate:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Invoice number {invoice_no} already exists (client "
                f"{existing.get('client_name')!r}, total {existing.get('grand_total')}, "
                f"saved {existing.get('created_at')}). Resubmit with confirm_duplicate=true "
                "to overwrite — stock will NOT be deducted again."
            ),
        )

    try:
        if existing is not None:
            saved = store.update(invoice_no, record, role=body.acting_role, actor=body.actor)
        else:
            saved = store.create(record, role=body.acting_role, actor=body.actor)
    except Exception as exc:
        raise _as_http_error(exc) from exc

    # A confirmed overwrite of a real duplicate never re-deducts stock —
    # the original invoice's deduction already stands, and re-running it
    # would double-count the same physical dispatch. This guard applies
    # regardless of the feature flag below.
    stock_deduction_skipped = existing is not None
    stock_deduction_applied = False
    if not stock_deduction_skipped:
        from agent_core.portal.stock_deduction_gate import is_stock_deduction_enabled

        # OFF by default (urgent fix, 2026-12-03) — Tally is the real
        # source of truth for stock, and these invoices are also entered
        # in Tally, so deducting here as well would double-count every
        # real dispatch. See the module docstring above.
        if is_stock_deduction_enabled():
            _deduct_stock(body.items, invoice_no, body.invoice_date, body.client_name)
            stock_deduction_applied = True
    invalidate("stock:")
    invalidate("overview:")
    invalidate("invoices:")

    result = dict(saved)
    result["stock_deduction_applied"] = stock_deduction_applied
    if gstin_warning:
        result["gstin_warning"] = gstin_warning
    if stock_deduction_skipped:
        result["stock_deduction_skipped"] = True
        result["stock_deduction_note"] = (
            "This invoice number already existed — the overwrite was confirmed, but stock was NOT "
            "deducted again (it was already deducted for the original invoice). Reconcile stock by hand "
            "if the item list actually changed."
        )
    return result


class PaymentUpdate(BaseModel):
    payment_status: str
    paid_amount: float = 0.0
    paid_date: str = ""
    acting_role: str = ""
    actor: str = ""


@router.put("/{invoice_no:path}/payment")
def update_payment(invoice_no: str, body: PaymentUpdate):
    """Payment status on its own endpoint: it is the one field that changes
    after an invoice is issued, and it must not require resubmitting the
    whole invoice (which would re-run the duplicate guard)."""
    if body.payment_status not in PAYMENT_STATUSES:
        raise HTTPException(status_code=400, detail=f"Payment status must be one of {', '.join(PAYMENT_STATUSES)}")
    try:
        saved = _store().update(
            invoice_no,
            {"payment_status": body.payment_status, "paid_amount": body.paid_amount, "paid_date": body.paid_date},
            role=body.acting_role,
            actor=body.actor,
        )
    except Exception as exc:
        raise _as_http_error(exc) from exc
    invalidate("invoices:")
    return saved
