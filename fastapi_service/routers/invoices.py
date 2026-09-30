import json
import os
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import invalidate

router = APIRouter()

STOCK_TRANSACTIONS_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock_transactions.json"


class InvoiceItem(BaseModel):
    desc: str
    qty: float
    unit: str = "Nos"
    rate: float


class InvoiceRequest(BaseModel):
    invoice_no: str = ""
    invoice_date: str
    client_name: str
    state: str = "Karnataka"
    po_no: str = ""
    items: list[InvoiceItem]
    gst_rate: float = 18.0


@router.get("/next-number")
def next_number():
    from modules_data import get_next_invoice_no
    return {"invoice_no": get_next_invoice_no()}


@router.get("/awarded")
def awarded():
    from modules_data import load_awarded
    return {"rows": load_awarded()}


@router.get("")
def list_invoices():
    from modules_data import load_sales_invoices
    return {"invoices": list(reversed(load_sales_invoices()))}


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


@router.post("")
def create_invoice(body: InvoiceRequest):
    from modules_data import calculate_gst, get_next_invoice_no, save_sales_invoice

    if not body.client_name or not body.items:
        raise HTTPException(status_code=400, detail="client_name and at least one item are required")

    subtotal = sum(i.qty * i.rate for i in body.items)
    if subtotal <= 0:
        raise HTTPException(status_code=400, detail="Items must have qty*rate > 0")

    invoice_no = body.invoice_no or get_next_invoice_no()
    gst_calc = calculate_gst(subtotal, body.gst_rate, body.state)

    record = {
        "invoice_no": invoice_no,
        "invoice_date": body.invoice_date,
        "client_name": body.client_name,
        "state": body.state,
        "po_no": body.po_no,
        "items": [i.model_dump() for i in body.items],
        "subtotal": subtotal,
        "gst_rate": body.gst_rate,
        "gst_type": gst_calc["type"],
        "cgst_amount": gst_calc["cgst_amount"],
        "sgst_amount": gst_calc["sgst_amount"],
        "igst_amount": gst_calc["igst_amount"],
        "gst_amount": gst_calc["gst_amount"],
        "grand_total": gst_calc["grand_total"],
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }

    if not save_sales_invoice(record):
        raise HTTPException(status_code=500, detail="Failed to save invoice")

    _deduct_stock(body.items, invoice_no, body.invoice_date, body.client_name)
    invalidate("stock:")
    invalidate("overview:")

    return record
