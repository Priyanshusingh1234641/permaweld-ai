import json

from fastapi import APIRouter
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set, invalidate

router = APIRouter()

OD_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\od_settings.json"


@router.get("/pl")
def pl(year: str | None = None):
    from smart_accounts import calculate_pl
    data, _ = get_or_set(f"accounts:pl:{year or 'all'}", ttl=600, loader=lambda: calculate_pl(year))
    return data


@router.get("/working-capital")
def working_capital():
    from smart_accounts import calculate_working_capital
    data, _ = get_or_set("accounts:wc", ttl=600, loader=calculate_working_capital)
    return data


@router.get("/gst")
def gst(year: str | None = None):
    from smart_accounts import calculate_gst_analysis
    data, _ = get_or_set(f"accounts:gst:{year or 'all'}", ttl=600, loader=lambda: calculate_gst_analysis(year))
    return data


@router.get("/salary")
def salary():
    from smart_accounts import calculate_salary_analysis
    data, _ = get_or_set("accounts:salary", ttl=600, loader=calculate_salary_analysis)
    return data


@router.get("/outstanding")
def outstanding():
    from smart_accounts import calculate_outstanding_analysis
    data, _ = get_or_set("accounts:outstanding", ttl=600, loader=calculate_outstanding_analysis)
    return data


@router.get("/cashflow")
def cashflow():
    def compute():
        from smart_accounts import calculate_pl, calculate_outstanding_analysis, load_all_billing
        pl_data = calculate_pl()
        out_data = calculate_outstanding_analysis()
        billing = load_all_billing()

        payment_status = []
        monthly_billing = []
        if not billing.empty:
            if "payment_status" in billing.columns:
                counts = billing["payment_status"].astype(str).value_counts()
                payment_status = [{"status": k, "count": int(v)} for k, v in counts.items()]
            if "date" in billing.columns and "invoice_amount" in billing.columns:
                import pandas as pd
                billing["date"] = pd.to_datetime(billing["date"], errors="coerce")
                billing["invoice_amount"] = pd.to_numeric(billing["invoice_amount"], errors="coerce").fillna(0)
                grouped = billing.dropna(subset=["date"]).groupby(billing["date"].dt.to_period("M"))["invoice_amount"].sum()
                monthly_billing = [{"month": str(k), "amount": float(v)} for k, v in grouped.items()]

        return {
            "total_revenue": pl_data.get("total_revenue", 0),
            # Never coerce an unavailable figure to 0 — changed
            # 2026-12-06. calculate_outstanding_analysis() returns None
            # for total_outstanding when Tally has no bill-wise data for
            # the current company (owner requirement 3), and `.get(...,
            # 0)` turned that honest "not available" into a confident
            # "zero outstanding" on the cash-flow page.
            "total_outstanding": out_data.get("total_outstanding"),
            "outstanding_available": out_data.get("total_outstanding") is not None,
            "payment_status": payment_status,
            "monthly_billing": monthly_billing,
            # The billing register was an Excel workbook, archived on
            # 2026-12-06. These two series are empty until they are
            # rebuilt on Tally; saying so beats an unexplained blank chart.
            "billing_available": not billing.empty,
            "billing_note": (
                None if not billing.empty else
                "Invoice-level billing breakdown is not available: it came from the billing Excel register, "
                "which was archived on 2026-12-06. Revenue and outstanding above are live from Tally."
            ),
        }

    data, _ = get_or_set("accounts:cashflow", ttl=600, loader=compute)
    return data


@router.get("/od-settings")
def od_settings():
    try:
        with open(OD_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"od_limit": 0, "bank": "", "rate": 0}


class OdSettingsRequest(BaseModel):
    od_limit: float
    bank: str = ""
    rate: float = 0


@router.post("/od-settings")
def update_od_settings(body: OdSettingsRequest):
    with open(OD_FILE, "w", encoding="utf-8") as f:
        json.dump(body.model_dump(), f)
    invalidate("accounts:")
    return {"status": "ok"}

# Phase 82 — the legacy POST /ask (CA Chat) endpoint was removed here.
# It called smart_accounts.py::ask_ca_agent(), now also removed — its one
# unique capability (P&L/GST/Salary/Working-Capital/OD Q&A) was migrated
# to the main /api/ai/chat path in Phase 79 (get_financial_summary), and
# its last two real callers (Next.js's /ca-chat, retired Phase 81; the
# legacy Streamlit and Vite/React apps) were retired this phase. Every
# other route in this file is untouched.
