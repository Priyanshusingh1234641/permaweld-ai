import os
from datetime import date as date_type, datetime

import pandas as pd
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set, invalidate
from services.data_helpers import append_row_creating_file, load_billing_df

router = APIRouter()

# ── Dropdown option lists — copied verbatim from login_dashboard.py's
# _sales_entry_tab / _tender_entry_tab / _stock_in_tab / _outstanding_update_tab
# / _tender_submission_tab so both apps show identical choices.
SALESPERSON_OPTIONS = ["CM", "PMB", "Venu", "Vijay", "Sathya", "Surender", "Sarma", "Krishna", "CTRL", "Other"]
EMPLOYEE_OPTIONS = ["CM", "PMB", "Venu", "Vijay", "Sathya", "Surender", "Sarma", "Krishna", "Other"]
STOCK_CATEGORY_OPTIONS = ["OMEGA", "MAGNA", "TLV", "CTRL", "NANO PAINT",
                          "VELPLEX", "ADDITIVE", "ZETA LUBE", "TLV REPAIR KIT", "Other"]
INDIAN_STATES = ["Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh",
                  "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka",
                  "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram",
                  "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
                  "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal", "Delhi",
                  "Jammu and Kashmir", "Puducherry", "Chandigarh"]
PAYMENT_STATUS_OPTIONS = ["Pending", "Received", "Partial"]
PO_STATUS_OPTIONS = ["Enquiry", "Quoted", "Order Received", "PO Received", "Cancelled"]
SUBMISSION_STATUS_OPTIONS = ["Submitted", "Pending", "In Progress", "Late", "Cancelled"]
SUBMISSION_MODE_OPTIONS = ["Online Portal", "Email", "Physical", "Courier", "Hand Delivery"]
PAYMENT_MODE_OPTIONS = ["NEFT", "RTGS", "Cheque", "Cash", "UPI", "DD"]


# MASTER TASK v3, Part 7 — audit trail for manual Data Entry saves
# (Sales/Billing/Tender/Stock In/Stock Dispatch/Tender Submission Log).
# Reuses the SAME established convention services/sales_excel_import.py's
# own _log_import() already uses (agent_core/integrations/
# activity_logging.py — the same append+truncate JSON file approach
# login_history.json already uses) — not a new logging mechanism, and
# never touches the Excel schemas those forms save to (which the legacy
# Streamlit app also reads/writes — adding a column there is a real,
# separate risk this deliberately avoids). Logs who/when/entry-type plus
# a few real, already-validated identifying fields only — never full
# free-text fields like narration/remarks/notes.
def _log_manual_entry(entry_type: str, username: str, identifying_fields: dict[str, object]) -> None:
    try:
        from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel
        from agent_core.integrations.activity_logging import build_activity_log, persist_activity_log

        who = username or "unknown"
        result = AgentResult(
            status=AgentStatus.SUCCESS,
            summary=f"{entry_type} entry saved by {who}",
            data={"entry_type": entry_type, "entered_by": who, **identifying_fields},
            risk_level=RiskLevel.LOW,
        )
        log = build_activity_log(
            agent_name="ManualDataEntry",
            trigger=entry_type,
            context_summary=f"entered_by={who}",
            result=result,
        )
        persist_activity_log(log)
    except Exception:
        # Audit logging must never fail the actual save — same rule
        # _log_import() already follows.
        pass


def _get_client_list() -> list:
    """Mirrors login_dashboard.py's get_client_list() — aggregates unique client
    names from Sales, Tender, Outstanding, Quotation logs."""
    clients: set[str] = set()
    try:
        from utils.sales_loader import get_available_years, load_register_by_year
        for yr in get_available_years():
            df = load_register_by_year(yr)
            if not df.empty and "client_name" in df.columns:
                clients.update(df["client_name"].dropna().unique().tolist())
    except Exception:
        pass
    try:
        from modules_data import load_tenders
        for t in load_tenders():
            if t.get("client_name"):
                clients.add(t["client_name"])
    except Exception:
        pass
    try:
        billing = load_billing_df()
        if not billing.empty and "client_name" in billing.columns:
            clients.update(billing["client_name"].dropna().unique().tolist())
    except Exception:
        pass
    try:
        import json as _json
        quote_log = r"C:\Users\rajpu\Desktop\permaweld_ai\data\quotations\quote_log.json"
        if os.path.exists(quote_log):
            with open(quote_log, encoding="utf-8") as f:
                for q in _json.load(f):
                    if q.get("client"):
                        clients.add(q["client"])
    except Exception:
        pass
    return sorted(c for c in clients if c and str(c).strip() not in ("nan", "None", ""))

STOCK_ENTRIES_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock\stock_entries.xlsx"
STOCK_ENTRIES_SHEET = "Stock Entries"
STOCK_ENTRIES_COLUMNS = ["Date", "Category", "Product", "Pack", "Qty In", "Qty Out",
                          "Client", "Place", "Supplier", "Invoice No", "Courier",
                          "Docket No", "Remarks", "Type", "Saved At"]

TENDER_SUBMISSION_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk2_tender\tender_submissions.xlsx"
TENDER_SUBMISSION_SHEET = "Submissions"

OUTSTANDING_ENTRIES_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk3_accounts\outstanding_entries.xlsx"
OUTSTANDING_ENTRIES_SHEET = "Payment Updates"
OUTSTANDING_ENTRIES_COLUMNS = ["Date", "Client", "Invoice No", "Amount Received",
                                "Payment Mode", "Transaction No", "Remarks", "Saved At"]


class SalesEntry(BaseModel):
    date: date_type
    client_name: str
    entry_type: str = "Product"
    product: str = ""
    voucher_no: str = ""
    salesperson: str = ""
    narration: str = ""
    quantity: float = 0
    rate: float = 0
    state: str = "Karnataka"
    gst_pct: float = 18.0
    # MASTER TASK v3, Part 7 — audit trail. Forwarded from the real
    # authenticated session by Express (never client-trusted) — same
    # convention sales_excel_import.py's own commit_import() already
    # established for "who did this."
    username: str = ""


class BillingEntry(BaseModel):
    date: date_type
    job_from: date_type
    job_to: date_type
    client_name: str
    po_no: str = ""
    centre: str = ""
    invoice_no: str
    amount: float
    service_type: str = ""
    executed_by: str = ""
    days: int = 1
    payment_status: str = "Pending"
    payment_received_date: date_type | None = None
    username: str = ""


class TenderEntry(BaseModel):
    date: date_type
    client_name: str
    entry_type: str = "Service"
    product: str = ""
    tender_value: float
    ref_no: str = ""
    quantity: float = 0
    po_status: str = "Enquiry"
    po_number: str = ""
    po_date: date_type | None = None
    employee: str = ""
    notes: str = ""
    username: str = ""


class StockInEntry(BaseModel):
    date: date_type
    category: str = ""
    product: str
    pack: str = ""
    qty_received: float
    supplier: str = ""
    invoice_no: str = ""
    remarks: str = ""
    username: str = ""


class StockDispatchEntry(BaseModel):
    date: date_type
    category: str = ""
    product: str
    client_name: str
    place: str = ""
    qty_dispatched: float
    invoice_no: str = ""
    courier: str = ""
    docket_no: str = ""
    remarks: str = ""
    username: str = ""


class TenderSubmissionEntry(BaseModel):
    submission_date: date_type
    client_name: str
    tender_ref: str = ""
    tender_title: str = ""
    tender_value: float = 0
    deadline: date_type
    submission_status: str = "Submitted"
    submission_mode: str = "Online"
    submitted_by: str = ""
    remarks: str = ""
    username: str = ""


class OutstandingUpdateEntry(BaseModel):
    payment_date: date_type
    client_name: str
    invoice_no: str = ""
    amount_received: float
    payment_mode: str = ""
    transaction_no: str = ""
    remarks: str = ""


@router.get("/meta")
def meta():
    """Dropdown option lists for every Data Entry form — client list is cached
    briefly since it scans several Excel/JSON sources."""
    clients, _ = get_or_set("data-entry:clients", ttl=120, loader=_get_client_list)
    return {
        "clients": clients,
        "salesperson_options": SALESPERSON_OPTIONS,
        "employee_options": EMPLOYEE_OPTIONS,
        "category_options": STOCK_CATEGORY_OPTIONS,
        "states": INDIAN_STATES,
        "payment_status_options": PAYMENT_STATUS_OPTIONS,
        "po_status_options": PO_STATUS_OPTIONS,
        "submission_status_options": SUBMISSION_STATUS_OPTIONS,
        "submission_mode_options": SUBMISSION_MODE_OPTIONS,
        "payment_mode_options": PAYMENT_MODE_OPTIONS,
    }


@router.get("/outstanding-summary")
def outstanding_summary():
    """Mirrors _outstanding_update_tab's 'Current Pending Clients' widget —
    top 10 clients by outstanding amount."""
    billing = load_billing_df()
    if billing.empty or "client_name" not in billing.columns or "outstanding_amount" not in billing.columns:
        return {"pending": []}
    pend = billing[pd.to_numeric(billing["outstanding_amount"], errors="coerce") > 0]
    if pend.empty:
        return {"pending": []}
    top = pend.groupby("client_name")["outstanding_amount"].sum().nlargest(10)
    return {"pending": [{"client": k, "amount": float(v)} for k, v in top.items()]}


@router.get("/client-list-for-outstanding")
def client_list_for_outstanding():
    """Client dropdown source for Outstanding Update — unique clients from billing only,
    matching login_dashboard.py's _outstanding_update_tab exactly."""
    billing = load_billing_df()
    if billing.empty or "client_name" not in billing.columns:
        return {"clients": []}
    return {"clients": sorted(billing["client_name"].dropna().unique().tolist())}


@router.get("/tender-submissions")
def tender_submissions():
    """Mirrors _tender_submission_tab's view section — all logged submissions,
    upcoming-deadline alerts, and summary stats."""
    if not os.path.exists(TENDER_SUBMISSION_FILE):
        return {"rows": [], "stats": {"total": 0, "submitted": 0, "pending": 0, "on_time": 0}, "upcoming": []}

    df = pd.read_excel(TENDER_SUBMISSION_FILE, sheet_name=TENDER_SUBMISSION_SHEET)
    df = df.dropna(how="all")
    if df.empty:
        return {"rows": [], "stats": {"total": 0, "submitted": 0, "pending": 0, "on_time": 0}, "upcoming": []}

    submitted = int((df["Submission Status"] == "Submitted").sum()) if "Submission Status" in df.columns else 0
    pending = int(df["Submission Status"].isin(["Pending", "In Progress"]).sum()) if "Submission Status" in df.columns else 0
    on_time = int((df["On Time"] == "Yes").sum()) if "On Time" in df.columns else int(df.get("On Time", pd.Series(dtype=bool)).sum())

    upcoming = []
    if "Deadline" in df.columns:
        dd = df.copy()
        dd["Deadline"] = pd.to_datetime(dd["Deadline"], errors="coerce")
        today = pd.Timestamp.today().normalize()
        soon = dd[
            (dd["Deadline"] >= today) & (dd["Deadline"] <= today + pd.Timedelta(days=7)) &
            (dd.get("Submission Status", pd.Series(dtype=str)).astype(str).str.lower() != "submitted")
        ]
        for _, row in soon.iterrows():
            days_left = (row["Deadline"] - today).days
            upcoming.append({
                "client_name": row.get("Client Name", ""), "tender_ref": row.get("Tender Ref", ""),
                "deadline": row["Deadline"].strftime("%Y-%m-%d"), "days_left": int(days_left),
            })

    return {
        "rows": df.fillna("").tail(100).to_dict(orient="records"),
        "stats": {"total": len(df), "submitted": submitted, "pending": pending, "on_time": on_time},
        "upcoming": upcoming,
    }


@router.get("/check-duplicate/sales")
def check_duplicate_sales(voucher_no: str = "", client_name: str = "", entry_date: str = ""):
    try:
        from utils.sales_loader import get_available_years, load_register_by_year
        years = get_available_years()
        if not years:
            return {"found": False, "messages": []}
        reg = load_register_by_year(years[-1])
        if reg.empty:
            return {"found": False, "messages": []}
        messages = []
        if voucher_no and "voucher_no" in reg.columns:
            match = reg[reg["voucher_no"].astype(str).str.strip().str.lower() == voucher_no.strip().lower()]
            if not match.empty:
                messages.append(f"Voucher No '{voucher_no}' already exists!")
        if client_name and "client_name" in reg.columns and "date" in reg.columns:
            reg = reg.copy()
            reg["date"] = pd.to_datetime(reg["date"], errors="coerce")
            same_day = reg[
                (reg["client_name"].astype(str).str.lower() == client_name.lower()) &
                (reg["date"].dt.strftime("%Y-%m-%d") == entry_date)
            ]
            if not same_day.empty:
                messages.append(f"Client '{client_name}' already has {len(same_day)} entry(ies) on {entry_date}!")
        return {"found": len(messages) > 0, "messages": messages}
    except Exception:
        return {"found": False, "messages": []}


@router.get("/check-duplicate/billing")
def check_duplicate_billing(invoice_no: str = "", client_name: str = ""):
    try:
        billing = load_billing_df()
        if billing.empty:
            return {"found": False, "messages": []}
        messages = []
        if invoice_no and "invoice_no" in billing.columns:
            match = billing[billing["invoice_no"].astype(str).str.strip().str.lower() == invoice_no.strip().lower()]
            if not match.empty:
                messages.append(f"Invoice No '{invoice_no}' already exists!")
        return {"found": len(messages) > 0, "messages": messages}
    except Exception:
        return {"found": False, "messages": []}


@router.get("/check-duplicate/tender")
def check_duplicate_tender(client_name: str = "", ref_no: str = ""):
    try:
        from utils.tender_loader import load_tender_data
        td = load_tender_data()
        frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
        if not frames:
            return {"found": False, "messages": []}
        tender_df = pd.concat(frames, ignore_index=True)
        messages = []
        if ref_no and "ref_no" in tender_df.columns:
            match = tender_df[tender_df["ref_no"].astype(str).str.strip().str.lower() == ref_no.strip().lower()]
            if not match.empty:
                messages.append(f"Ref No '{ref_no}' already exists!")
        if client_name and "client_name" in tender_df.columns:
            match = tender_df[tender_df["client_name"].astype(str).str.lower() == client_name.lower()]
            if not match.empty:
                messages.append(f"Client '{client_name}' already has {len(match)} tender(s)!")
        return {"found": len(messages) > 0, "messages": messages}
    except Exception:
        return {"found": False, "messages": []}


@router.get("/check-duplicate/quotation")
def check_duplicate_quotation(client_name: str = "", entry_date: str = "", grand_total: float = 0.0):
    """Smart Features Phase 5. Same shape/style as check_duplicate_sales/
    billing/tender above — reuses quotation.py's own _load_log() (the exact
    data GET /quotation/history already serves) rather than a second
    quotation store. Advisory only: never blocks, never deletes, never
    modifies quote_log.json."""
    try:
        from routers.quotation import _load_log

        log = _load_log()
        if not log:
            return {"found": False, "messages": []}
        messages = []
        if client_name and entry_date:
            same_day = [
                q for q in log
                if str(q.get("client_name", q.get("client", ""))).strip().lower() == client_name.strip().lower()
                and str(q.get("date", "")) == entry_date
            ]
            if same_day:
                messages.append(f"Client '{client_name}' already has {len(same_day)} quotation(s) on {entry_date}!")
        if client_name and grand_total > 0:
            same_amount = [
                q for q in log
                if str(q.get("client_name", q.get("client", ""))).strip().lower() == client_name.strip().lower()
                and abs(float(q.get("grand_total", 0)) - grand_total) < 1.0
            ]
            if same_amount:
                refs = ", ".join(q.get("quote_no", "?") for q in same_amount[:5])
                messages.append(f"Client '{client_name}' already has a quotation for a matching amount ({refs})!")
        return {"found": len(messages) > 0, "messages": messages}
    except Exception:
        return {"found": False, "messages": []}


@router.post("/sales")
def sales_entry(body: SalesEntry):
    from utils.data_entry import add_sales_entry

    value = body.quantity * body.rate
    if not body.client_name or value <= 0:
        raise HTTPException(status_code=400, detail="client_name and quantity*rate > 0 are required")

    is_karnataka = body.state.strip().lower() == "karnataka"
    half_pct = round(body.gst_pct / 2, 1)
    if is_karnataka:
        cgst_amt = round(value * half_pct / 100, 2)
        sgst_amt = round(value * half_pct / 100, 2)
        igst_amt = 0.0
        gst_type = "CGST+SGST"
    else:
        cgst_amt = 0.0
        sgst_amt = 0.0
        igst_amt = round(value * body.gst_pct / 100, 2)
        gst_type = "IGST"
    gst_amount = cgst_amt + sgst_amt + igst_amt
    grand_total = round(value + gst_amount, 2)

    # Same Excel header names the still-running Streamlit app writes, so both
    # apps append to the same "New Entries" sheet with a consistent schema.
    save_data = {
        "Date": str(body.date),
        "client name": body.client_name,
        "Type": body.entry_type,
        "Consignee": body.product,
        "Voucher No.": body.voucher_no,
        "Narration": body.narration,
        "Quantity": body.quantity,
        "Rate": body.rate,
        "Value": round(value, 2),
        "State": body.state,
        "GST Type": gst_type,
        "GST %": body.gst_pct,
        "CGST Amt": cgst_amt,
        "SGST Amt": sgst_amt,
        "IGST Amt": igst_amt,
        "GST Amount": round(gst_amount, 2),
        "Gross Total": grand_total,
        "Salesperson": body.salesperson,
    }

    if not add_sales_entry(save_data):
        raise HTTPException(status_code=500, detail="Failed to save sales entry")
    invalidate("sales:")
    invalidate("overview:")
    _log_manual_entry("sales", body.username, {"client_name": body.client_name, "voucher_no": body.voucher_no, "grand_total": grand_total})
    return {"status": "ok", "grand_total": grand_total, "gst_amount": gst_amount}


class VoiceSalesEntryParseRequest(BaseModel):
    transcript: str


# MASTER TASK v3, Part 7 — "voice entry with tap-to-save." This endpoint
# NEVER writes anything — it only turns a spoken sentence into a DRAFT
# set of Sales Entry fields for the frontend to pre-fill. The human must
# still review the pre-filled form and tap the existing "Save Sales
# Entry" button, which goes through the unchanged POST /sales endpoint
# above (same duplicate-check, same GST calculation, same save path) -
# satisfying the hard safety rule "voice never writes" structurally,
# not just by convention: there is no write call anywhere in this
# function. Reuses utils.ai_helper.ask_claude() — the SAME one-shot
# Claude wrapper document_reader.py's own PDF/photo extraction already
# uses (Document Intake Agent), just text instead of vision input - not
# a new AI integration.
@router.post("/voice-parse/sales")
def voice_parse_sales(body: VoiceSalesEntryParseRequest):
    if not body.transcript or not body.transcript.strip():
        raise HTTPException(status_code=400, detail="transcript is required")

    import json

    from utils.ai_helper import ask_claude

    system = (
        "You are a data-entry assistant for an Indian industrial company's sales register. "
        "Extract fields from one spoken sentence (English, Hindi, or Hinglish) into ONLY a "
        "valid JSON object, nothing else - no markdown fences, no commentary."
    )
    prompt = (
        "Extract Sales Entry fields from this spoken sentence:\n"
        f'"{body.transcript}"\n\n'
        "Return ONLY this JSON shape, with an empty string/0 for anything not mentioned - "
        "never guess a value that was not actually said:\n"
        "{\n"
        '  "client_name": "string",\n'
        '  "product": "string",\n'
        '  "quantity": number,\n'
        '  "rate": number,\n'
        '  "voucher_no": "string",\n'
        '  "state": "string",\n'
        '  "narration": "string"\n'
        "}"
    )
    raw = ask_claude(prompt, system=system)
    if raw.startswith("AI Error"):
        return {"status": "UNAVAILABLE", "reason": raw}

    cleaned = raw.strip()
    if "```json" in cleaned:
        cleaned = cleaned.split("```json")[1].split("```")[0]
    elif "```" in cleaned:
        cleaned = cleaned.split("```")[1].split("```")[0]

    try:
        draft = json.loads(cleaned.strip())
    except (json.JSONDecodeError, ValueError):
        return {"status": "UNAVAILABLE", "reason": "Could not understand a sales entry from what was said — please fill the form manually."}

    if not isinstance(draft, dict):
        return {"status": "UNAVAILABLE", "reason": "Could not understand a sales entry from what was said — please fill the form manually."}

    return {"status": "OK", "draft": draft, "transcript": body.transcript}


@router.post("/billing")
def billing_entry(body: BillingEntry):
    from utils.data_entry import add_billing_entry

    if not body.client_name or not body.invoice_no:
        raise HTTPException(status_code=400, detail="client_name and invoice_no are required")

    data = {
        "Sl. No.": "",
        "Company": body.client_name,
        "PO No.": body.po_no,
        "Centre": body.centre,
        "Invoice No.": body.invoice_no,
        "Date": str(body.date),
        "Amount [without tax]": body.amount,
        "Type of Service": body.service_type,
        "Job Executed By": body.executed_by,
        "No. of Days": body.days,
        "Payment Status": body.payment_status,
        "From": str(body.job_from),
        "To": str(body.job_to),
        "Payment Received Date": str(body.payment_received_date) if body.payment_status == "Received" and body.payment_received_date else "",
    }

    if not add_billing_entry(data):
        raise HTTPException(status_code=500, detail="Failed to save billing entry")
    invalidate("accounts:")
    invalidate("overview:")
    _log_manual_entry("billing", body.username, {"client_name": body.client_name, "invoice_no": body.invoice_no, "amount": body.amount})
    return {"status": "ok"}


@router.post("/tender")
def tender_entry(body: TenderEntry):
    from utils.data_entry import add_tender_entry

    if not body.client_name or body.tender_value <= 0:
        raise HTTPException(status_code=400, detail="client_name and tender_value > 0 are required")

    data = {
        "Date": str(body.date),
        "client_name": body.client_name,
        "Type": body.entry_type,
        "product": body.product,
        "tender_value": body.tender_value,
        "ref_no": body.ref_no,
        "quantity": body.quantity,
        "po_status": body.po_status,
        "po_number": body.po_number,
        "po_date": str(body.po_date) if body.po_date else "",
        "employee": body.employee,
        "notes": body.notes,
    }

    if not add_tender_entry(data):
        raise HTTPException(status_code=500, detail="Failed to save tender entry")
    invalidate("tender:")
    invalidate("overview:")
    _log_manual_entry("tender", body.username, {"client_name": body.client_name, "ref_no": body.ref_no, "tender_value": body.tender_value})
    return {"status": "ok"}


@router.post("/stock-in")
def stock_in(body: StockInEntry):
    if not body.product or body.qty_received <= 0:
        raise HTTPException(status_code=400, detail="product and qty_received > 0 are required")

    row = {
        "Date": str(body.date), "Category": body.category, "Product": body.product,
        "Pack": body.pack, "Qty In": body.qty_received, "Supplier": body.supplier,
        "Invoice No": body.invoice_no, "Remarks": body.remarks, "Type": "IN",
        "Saved At": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    append_row_creating_file(STOCK_ENTRIES_FILE, STOCK_ENTRIES_SHEET, STOCK_ENTRIES_COLUMNS, row)
    invalidate("stock:")
    invalidate("overview:")
    _log_manual_entry("stock_in", body.username, {"product": body.product, "qty_received": body.qty_received})
    return {"status": "ok"}


@router.post("/stock-dispatch")
def stock_dispatch(body: StockDispatchEntry):
    if not body.product or not body.client_name or body.qty_dispatched <= 0:
        raise HTTPException(status_code=400, detail="product, client_name and qty_dispatched > 0 are required")

    row = {
        "Date": str(body.date), "Category": body.category, "Product": body.product,
        "Client": body.client_name, "Place": body.place, "Qty Out": body.qty_dispatched,
        "Invoice No": body.invoice_no, "Courier": body.courier, "Docket No": body.docket_no,
        "Remarks": body.remarks, "Type": "OUT",
        "Saved At": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    append_row_creating_file(STOCK_ENTRIES_FILE, STOCK_ENTRIES_SHEET, STOCK_ENTRIES_COLUMNS, row)
    invalidate("stock:")
    invalidate("overview:")
    _log_manual_entry("stock_dispatch", body.username, {"product": body.product, "client_name": body.client_name, "qty_dispatched": body.qty_dispatched})
    return {"status": "ok"}


@router.post("/sales-import/preview")
async def sales_import_preview(file: UploadFile = File(...)):
    """Stock module -> Sales tab -> "Import Sales/Dispatch Excel". Parses
    and classifies rows (new/duplicate/conflict/rejected) against the real
    existing data — writes NOTHING. See services/sales_excel_import.py's
    own module docstring for the full design (append-only, duplicate/
    conflict rules, what gets posted on commit)."""
    from services.sales_excel_import import WorkbookError, build_preview, parse_workbook

    data = await file.read()
    try:
        parsed = await run_in_threadpool(parse_workbook, data, file.filename or "")
        return await run_in_threadpool(build_preview, parsed)
    except WorkbookError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/sales-import/commit")
async def sales_import_commit(file: UploadFile = File(...), username: str = Form("")):
    """Re-parses and re-validates the SAME file fresh (never trusts a
    prior preview) and writes only genuinely new rows. Returns the real,
    final counts — never estimates."""
    from services.sales_excel_import import WorkbookError, commit_import

    data = await file.read()
    try:
        return await run_in_threadpool(commit_import, data, file.filename or "", username or "unknown")
    except WorkbookError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tender-submission")
def tender_submission(body: TenderSubmissionEntry):
    if not body.client_name:
        raise HTTPException(status_code=400, detail="client_name is required")

    days_to_deadline = (body.deadline - body.submission_date).days
    row = {
        "Submission Date": str(body.submission_date), "Client Name": body.client_name,
        "Tender Ref": body.tender_ref, "Tender Title": body.tender_title,
        "Tender Value": body.tender_value, "Deadline": str(body.deadline),
        "Submission Status": body.submission_status, "Submission Mode": body.submission_mode,
        "Submitted By": body.submitted_by, "Remarks": body.remarks,
        "Days to Deadline": days_to_deadline, "On Time": days_to_deadline >= 0,
    }
    columns = list(row.keys())
    append_row_creating_file(TENDER_SUBMISSION_FILE, TENDER_SUBMISSION_SHEET, columns, row)
    invalidate("tender:")
    _log_manual_entry("tender_submission", body.username, {"client_name": body.client_name, "tender_ref": body.tender_ref})
    return {"status": "ok"}


@router.get("/entries")
def view_entries(show: str = "sales,billing,tender,stock"):
    """Mirrors login_dashboard.py's _view_entries_tab — shows what's just been
    added via the entry forms above, per desk (sales/billing/tender/stock)."""
    types = [t.strip() for t in show.split(",") if t.strip()]
    result: dict = {}

    if "sales" in types:
        from utils.data_entry import get_new_entries, SALES_FILE

        df = get_new_entries(SALES_FILE)
        result["sales"] = df.fillna("").tail(50).to_dict(orient="records") if not df.empty else []

    if "billing" in types:
        from utils.data_entry import get_new_entries, BILLING_FILE

        df = get_new_entries(BILLING_FILE)
        result["billing"] = df.fillna("").tail(50).to_dict(orient="records") if not df.empty else []

    if "tender" in types:
        from utils.data_entry import get_new_entries, TENDER_FILE

        df = get_new_entries(TENDER_FILE)
        result["tender"] = df.fillna("").tail(50).to_dict(orient="records") if not df.empty else []

    if "stock" in types:
        if os.path.exists(STOCK_ENTRIES_FILE):
            df = pd.read_excel(STOCK_ENTRIES_FILE, sheet_name=STOCK_ENTRIES_SHEET)
            df = df.dropna(how="all").tail(50)
            in_qty = pd.to_numeric(df.loc[df["Type"] == "IN", "Qty In"], errors="coerce").sum() if not df.empty else 0
            out_qty = pd.to_numeric(df.loc[df["Type"] == "OUT", "Qty Out"], errors="coerce").sum() if not df.empty else 0
            result["stock"] = {
                "rows": df.fillna("").to_dict(orient="records") if not df.empty else [],
                "total_in": float(in_qty),
                "total_out": float(out_qty),
            }
        else:
            result["stock"] = {"rows": [], "total_in": 0, "total_out": 0}

    return result


class OutstandingEntryValidationError(ValueError):
    """Raised by _write_outstanding_entry for the same invalid-input cases
    outstanding_update() has always rejected — kept as a plain exception
    (not HTTPException) so this function has no FastAPI dependency and can
    be called directly from a non-HTTP context (Phase 73B's AI tool)."""


def _write_outstanding_entry(
    payment_date,
    client_name: str,
    invoice_no: str,
    amount_received: float,
    payment_mode: str,
    transaction_no: str,
    remarks: str,
    file_path: str | None = None,
) -> dict:
    """The exact write outstanding_update() has always performed, extracted
    verbatim (Phase 73B) so both the manual route and the AI
    record_payment_received tool call ONE implementation — never two. Same
    validation, same row shape, same cache invalidation.

    `file_path` is resolved from the module-level OUTSTANDING_ENTRIES_FILE
    at CALL time (not as a mutable default bound at def-time) specifically
    so tests can `monkeypatch.setattr(data_entry, "OUTSTANDING_ENTRIES_FILE", tmp_path)`
    and have EVERY caller that omits file_path — including the
    record_payment_received tool, which never passes one — redirect to the
    isolated temp file. A def-time default here would silently keep
    writing to the real workbook regardless of that patch."""
    if file_path is None:
        file_path = OUTSTANDING_ENTRIES_FILE
    if not client_name or amount_received <= 0:
        raise OutstandingEntryValidationError("client_name and amount_received > 0 are required")

    row = {
        "Date": str(payment_date), "Client": client_name, "Invoice No": invoice_no,
        "Amount Received": amount_received, "Payment Mode": payment_mode,
        "Transaction No": transaction_no, "Remarks": remarks,
        "Saved At": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    append_row_creating_file(file_path, OUTSTANDING_ENTRIES_SHEET, OUTSTANDING_ENTRIES_COLUMNS, row)
    if file_path == OUTSTANDING_ENTRIES_FILE:
        invalidate("accounts:")
        invalidate("overview:")
    return row


def _check_duplicate_outstanding(
    client_name: str,
    payment_date: str,
    amount_received: float,
    file_path: str | None = None,
) -> dict:
    """Mirrors check_duplicate_quotation's exact shape/style (same-day /
    same-amount matching, advisory only — never blocks, never deletes,
    never modifies the workbook), applied to outstanding_entries.xlsx
    instead of quote_log.json. Phase 73B.

    `file_path` is resolved from the module-level OUTSTANDING_ENTRIES_FILE
    at CALL time, same reasoning as _write_outstanding_entry above — so a
    test's `monkeypatch.setattr(data_entry, "OUTSTANDING_ENTRIES_FILE", tmp_path)`
    reaches this function too, including when called from the
    record_payment_received tool, which never passes file_path."""
    if file_path is None:
        file_path = OUTSTANDING_ENTRIES_FILE
    try:
        if not os.path.exists(file_path):
            return {"found": False, "messages": []}
        import openpyxl

        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        if OUTSTANDING_ENTRIES_SHEET not in wb.sheetnames:
            return {"found": False, "messages": []}
        ws = wb[OUTSTANDING_ENTRIES_SHEET]
        rows = [r for r in ws.iter_rows(min_row=2, values_only=True) if r and r[1]]

        messages = []
        if client_name and payment_date:
            same_day = [
                r for r in rows
                if str(r[1] or "").strip().lower() == client_name.strip().lower() and str(r[0] or "") == str(payment_date)
            ]
            if same_day:
                messages.append(f"Client '{client_name}' already has {len(same_day)} payment(s) recorded on {payment_date}!")
        if client_name and amount_received > 0:
            same_amount = [
                r for r in rows
                if str(r[1] or "").strip().lower() == client_name.strip().lower() and abs(float(r[3] or 0) - amount_received) < 1.0
            ]
            if same_amount:
                messages.append(f"Client '{client_name}' already has a payment recorded for a matching amount (Rs {amount_received:,.2f})!")
        return {"found": len(messages) > 0, "messages": messages}
    except Exception:
        return {"found": False, "messages": []}


@router.get("/check-duplicate/outstanding")
def check_duplicate_outstanding(client_name: str = "", payment_date: str = "", amount_received: float = 0.0):
    """Same shape/style as check_duplicate_sales/billing/tender/quotation
    above. Advisory only: never blocks, never deletes, never modifies
    outstanding_entries.xlsx. Phase 73B — added so record_payment_received
    (and, in future, the manual form) can both surface this warning."""
    return _check_duplicate_outstanding(client_name, payment_date, amount_received)


@router.post("/outstanding-update")
def outstanding_update(body: OutstandingUpdateEntry):
    try:
        _write_outstanding_entry(
            body.payment_date, body.client_name, body.invoice_no, body.amount_received,
            body.payment_mode, body.transaction_no, body.remarks,
        )
    except OutstandingEntryValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "ok"}
