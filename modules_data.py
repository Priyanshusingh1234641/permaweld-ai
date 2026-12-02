"""
Permaweld — Tender, Awarded & Sales Data Manager
Handles all 3 modules with linking
"""
import os
import json
import pandas as pd
from datetime import datetime

DATA_DIR      = r"C:\Users\rajpu\Desktop\permaweld_ai\data"
TENDER_FILE   = os.path.join(DATA_DIR, "tenders.json")
AWARDED_FILE  = os.path.join(DATA_DIR, "awarded.json")
SALES_FILE    = os.path.join(DATA_DIR, "sales_invoices.json")

# The states list and the GST rates now live in agent_core.portal.states /
# .gst — one source of truth, and the states there carry their GST state
# codes (Mani's 21 May email asks for State Code to fill in automatically,
# which this list could never do). Re-exported under the old names so every
# existing caller keeps working unchanged.
from agent_core.portal import GST_RATES, INDIAN_STATES  # noqa: E402,F401


# ════════════════════════════════════════════════════════════
# TENDER / QUOTATION
# ════════════════════════════════════════════════════════════
def load_tenders() -> list:
    try:
        if os.path.exists(TENDER_FILE):
            with open(TENDER_FILE, "r", encoding='utf-8') as f:
                return json.load(f)
    except: pass
    return []


def save_tender(data: dict) -> bool:
    try:
        tenders = load_tenders()
        # Check if offer_no exists — update
        for i, t in enumerate(tenders):
            if t.get("offer_no") == data.get("offer_no"):
                tenders[i] = data
                with open(TENDER_FILE, "w", encoding='utf-8') as f:
                    json.dump(tenders, f, indent=2, default=str)
                return True
        # New entry
        tenders.append(data)
        with open(TENDER_FILE, "w", encoding='utf-8') as f:
            json.dump(tenders, f, indent=2, default=str)
        return True
    except Exception as e:
        print(f"Save tender error: {e}")
        return False


def delete_tender(offer_no: str) -> bool:
    try:
        tenders = load_tenders()
        tenders = [t for t in tenders if t.get("offer_no") != offer_no]
        with open(TENDER_FILE, "w", encoding='utf-8') as f:
            json.dump(tenders, f, indent=2, default=str)
        return True
    except:
        return False


def get_tender_df() -> pd.DataFrame:
    tenders = load_tenders()
    if not tenders:
        return pd.DataFrame()
    return pd.DataFrame(tenders)


# ════════════════════════════════════════════════════════════
# AWARDED MODULE
# ════════════════════════════════════════════════════════════
def load_awarded() -> list:
    try:
        if os.path.exists(AWARDED_FILE):
            with open(AWARDED_FILE, "r", encoding='utf-8') as f:
                return json.load(f)
    except: pass
    return []


def save_awarded(data: dict) -> bool:
    try:
        awarded = load_awarded()
        for i, a in enumerate(awarded):
            if a.get("offer_no") == data.get("offer_no"):
                awarded[i] = data
                with open(AWARDED_FILE, "w", encoding='utf-8') as f:
                    json.dump(awarded, f, indent=2, default=str)
                return True
        awarded.append(data)
        with open(AWARDED_FILE, "w", encoding='utf-8') as f:
            json.dump(awarded, f, indent=2, default=str)
        return True
    except Exception as e:
        print(f"Save awarded error: {e}")
        return False


def get_awarded_df() -> pd.DataFrame:
    awarded = load_awarded()
    if not awarded:
        return pd.DataFrame()
    return pd.DataFrame(awarded)


# ════════════════════════════════════════════════════════════
# SALES / INVOICE MODULE
# ════════════════════════════════════════════════════════════
def load_sales_invoices() -> list:
    try:
        if os.path.exists(SALES_FILE):
            with open(SALES_FILE, "r", encoding='utf-8') as f:
                return json.load(f)
    except: pass
    return []


def save_sales_invoice(data: dict) -> bool:
    try:
        invoices = load_sales_invoices()
        for i, inv in enumerate(invoices):
            if inv.get("invoice_no") == data.get("invoice_no"):
                invoices[i] = data
                with open(SALES_FILE, "w", encoding='utf-8') as f:
                    json.dump(invoices, f, indent=2, default=str)
                return True
        invoices.append(data)
        with open(SALES_FILE, "w", encoding='utf-8') as f:
            json.dump(invoices, f, indent=2, default=str)
        return True
    except Exception as e:
        print(f"Save invoice error: {e}")
        return False


def get_sales_invoice_df() -> pd.DataFrame:
    invoices = load_sales_invoices()
    if not invoices:
        return pd.DataFrame()
    return pd.DataFrame(invoices)


def calculate_gst(amount: float, gst_rate: float, state: str, apply_gst: bool = True) -> dict:
    """GST split for an already-computed amount.

    Thin adapter over agent_core.portal.gst.compute_totals (the one real
    implementation) kept at this name and shape so existing callers —
    fastapi_service/routers/invoices.py — keep working unchanged. Three
    things this gains over the hand-rolled version it replaces:
      - rounds to 2 decimals (an invoice figure, not a raw float), and
        derives CGST+SGST from the halves so they always sum to gst_amount
      - resolves the state properly, so "KARNATAKA " or an old alias no
        longer silently falls through to IGST
      - carries the amount in words, which Mani's email asks for
    """
    from agent_core.portal import amount_in_words, compute_totals

    totals = compute_totals(
        [{"qty": 1, "rate": amount}], state=state, apply_gst=apply_gst, gst_rate=gst_rate
    )
    return {
        "subtotal":    totals["subtotal"],
        "cgst_rate":   totals["cgst_rate"],
        "sgst_rate":   totals["sgst_rate"],
        "cgst_amount": totals["cgst_amount"],
        "sgst_amount": totals["sgst_amount"],
        "igst_rate":   totals["igst_rate"],
        "igst_amount": totals["igst_amount"],
        "gst_amount":  totals["gst_amount"],
        "grand_total": totals["grand_total"],
        "grand_total_in_words": amount_in_words(totals["grand_total"]),
        "type":        totals["gst_type"],
    }


def get_financial_year() -> str:
    """Returns current financial year string like '2026-27'."""
    now = datetime.now()
    if now.month >= 4:
        return f"{now.year}-{str(now.year+1)[2:]}"
    return f"{now.year-1}-{str(now.year)[2:]}"


def get_next_offer_no() -> str:
    tenders = load_tenders()
    year = datetime.now().year
    if not tenders:
        return f"PWL/OFF/{year}/001"
    nos = [t.get("offer_no","") for t in tenders]
    try:
        last = sorted(nos)[-1]
        num  = int(last.split("/")[-1]) + 1
        return f"PWL/OFF/{year}/{num:03d}"
    except:
        return f"PWL/OFF/{year}/{len(tenders)+1:03d}"


def get_next_invoice_no() -> str:
    invoices = load_sales_invoices()
    if not invoices:
        year = datetime.now().year
        return f"PWL/INV/{year}/001"
    nos = [i.get("invoice_no","") for i in invoices]
    try:
        last = sorted(nos)[-1]
        num  = int(last.split("/")[-1]) + 1
        year = datetime.now().year
        return f"PWL/INV/{year}/{num:03d}"
    except:
        year = datetime.now().year
        return f"PWL/INV/{year}/{len(invoices)+1:03d}"