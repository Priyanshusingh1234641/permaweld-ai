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

INDIAN_STATES = [
    "Andhra Pradesh","Arunachal Pradesh","Assam","Bihar","Chhattisgarh",
    "Goa","Gujarat","Haryana","Himachal Pradesh","Jharkhand","Karnataka",
    "Kerala","Madhya Pradesh","Maharashtra","Manipur","Meghalaya","Mizoram",
    "Nagaland","Odisha","Punjab","Rajasthan","Sikkim","Tamil Nadu","Telangana",
    "Tripura","Uttar Pradesh","Uttarakhand","West Bengal",
    "Andaman and Nicobar Islands","Chandigarh","Dadra and Nagar Haveli",
    "Daman and Diu","Delhi","Jammu and Kashmir","Ladakh","Lakshadweep","Puducherry"
]

GST_RATES = [0, 5, 12, 18, 28]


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


def calculate_gst(amount: float, gst_rate: float, state: str) -> dict:
    """Calculate GST based on state"""
    gst_amount = amount * gst_rate / 100
    is_karnataka = state.lower() == "karnataka"

    if is_karnataka:
        return {
            "subtotal":    amount,
            "cgst_rate":   gst_rate / 2,
            "sgst_rate":   gst_rate / 2,
            "cgst_amount": gst_amount / 2,
            "sgst_amount": gst_amount / 2,
            "igst_rate":   0,
            "igst_amount": 0,
            "gst_amount":  gst_amount,
            "grand_total": amount + gst_amount,
            "type":        "CGST+SGST"
        }
    else:
        return {
            "subtotal":    amount,
            "cgst_rate":   0,
            "sgst_rate":   0,
            "cgst_amount": 0,
            "sgst_amount": 0,
            "igst_rate":   gst_rate,
            "igst_amount": gst_amount,
            "gst_amount":  gst_amount,
            "grand_total": amount + gst_amount,
            "type":        "IGST"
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