import pandas as pd
from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.data_helpers import load_billing_df

router = APIRouter()


def _load_data():
    """Same inputs as agents/prediction_agent.py's PredictionAgent, but sourced via
    the already-proven utils/*_loader.py functions — _load_all_data() there imports
    the entire login_dashboard.py module (8s+, and returns 0 sales rows outside a
    real Streamlit run), so we don't call it directly."""
    from utils.sales_loader import get_available_years, load_register_by_year
    from utils.tender_loader import get_combined_tender_df

    years = get_available_years()
    sales_reg = load_register_by_year(years[-1]) if years else pd.DataFrame()
    tender_df = get_combined_tender_df()
    billing = load_billing_df()
    return sales_reg, tender_df, billing


class TenderWinRequest(BaseModel):
    client_name: str
    tender_value: float
    product_type: str
    competition: str = "medium"


class CashFlowRequest(BaseModel):
    months_ahead: int = 1


class PricingRequest(BaseModel):
    client_name: str
    service_type: str
    scope_details: str
    target_margin: float = 30.0


def _predict_tender_win(body: TenderWinRequest) -> dict:
    from utils.ai_helper import ask_claude

    sales_reg, tender_df, _ = _load_data()

    total_tx = len(sales_reg)
    client_tx = len(sales_reg[sales_reg["client_name"] == body.client_name]) if "client_name" in sales_reg.columns else 0
    client_rev = 0.0
    if "client_name" in sales_reg.columns and "gross_total" in sales_reg.columns:
        cl_df = sales_reg[sales_reg["client_name"] == body.client_name]
        client_rev = float(pd.to_numeric(cl_df["gross_total"], errors="coerce").sum())

    total_tenders = len(tender_df)
    po_received = 0
    if "po_status" in tender_df.columns:
        po_received = len(tender_df[tender_df["po_status"].astype(str).str.lower().str.contains("order received|received", na=False)])
    win_rate = po_received / total_tenders * 100 if total_tenders > 0 else 0

    client_tenders = pd.DataFrame()
    if not tender_df.empty and "client_name" in tender_df.columns:
        client_tenders = tender_df[tender_df["client_name"] == body.client_name]

    top_clients = ""
    if "client_name" in sales_reg.columns and "gross_total" in sales_reg.columns:
        top = sales_reg.groupby("client_name")["gross_total"].sum().nlargest(5)
        top_clients = " | ".join([f"{cl}: Rs {rv:,.0f}" for cl, rv in top.items()])

    prompt = f"""You are Permaweld's AI Tender Analyst with 36 years of experience.

COMPANY PERFORMANCE:
- Overall PO Win Rate: {win_rate:.1f}% ({po_received}/{total_tenders} tenders)
- Total Sales Transactions: {total_tx}
- Top 5 Revenue Clients: {top_clients}

CLIENT "{body.client_name}" HISTORY:
- Past Transactions: {client_tx}
- Total Revenue from Client: Rs {client_rev:,.0f}
- Past Tenders: {len(client_tenders)}

NEW TENDER:
- Client: {body.client_name}
- Value: Rs {body.tender_value:,.0f}
- Product/Service: {body.product_type}
- Competition: {body.competition}

Analyze and provide:
1. WIN PROBABILITY: X% (be specific)
2. KEY STRENGTHS: Why will we win?
3. RISK FACTORS: What could go wrong?
4. RECOMMENDATIONS: How to increase win chances?
5. SUGGESTED STRATEGY: How to approach this tender?

Be specific with numbers. English response."""

    analysis = ask_claude(prompt)
    return {
        "client": body.client_name,
        "tender_value": body.tender_value,
        "product": body.product_type,
        "overall_rate": f"{win_rate:.1f}%",
        "client_history": f"{client_tx} transactions | Rs {client_rev:,.0f}",
        "analysis": analysis,
    }


def _predict_cash_flow(body: CashFlowRequest) -> dict:
    from utils.ai_helper import ask_claude
    from utils.outstanding_loader import load_outstanding

    sales_reg, tender_df, billing = _load_data()
    out_data = load_outstanding()
    out_df = out_data.get("sheet1", pd.DataFrame()) if isinstance(out_data, dict) else pd.DataFrame()

    total_outstanding = 0.0
    pending_amt = 0.0
    pending_count = 0
    if not billing.empty:
        if "outstanding_amount" in billing.columns:
            total_outstanding = float(pd.to_numeric(billing["outstanding_amount"], errors="coerce").sum())
        if "payment_status" in billing.columns:
            pend = billing[billing["payment_status"].astype(str).str.lower() == "pending"]
            pending_count = len(pend)
            if "outstanding_amount" in pend.columns:
                pending_amt = float(pd.to_numeric(pend["outstanding_amount"], errors="coerce").sum())

    critical_amt = 0.0
    if not out_df.empty and "aging_category" in out_df.columns and "total_outstanding" in out_df.columns:
        crit = out_df[out_df["aging_category"].astype(str).str.contains("Critical", na=False)]
        critical_amt = float(pd.to_numeric(crit["total_outstanding"], errors="coerce").sum())

    pending_po_val = 0.0
    if not tender_df.empty and "po_status" in tender_df.columns and "tender_value" in tender_df.columns:
        pending_po = tender_df[~tender_df["po_status"].astype(str).str.lower().str.contains("order received|received", na=False)]
        pending_po_val = float(pd.to_numeric(pending_po["tender_value"], errors="coerce").sum())

    monthly_avg = 0.0
    if not sales_reg.empty and "date" in sales_reg.columns and "gross_total" in sales_reg.columns:
        s2 = sales_reg.copy()
        s2["month"] = pd.to_datetime(s2["date"], errors="coerce").dt.to_period("M")
        monthly = s2.groupby("month")["gross_total"].sum()
        monthly_avg = float(monthly.mean()) if not monthly.empty else 0.0

    top_out_text = ""
    if not billing.empty and "client_name" in billing.columns and "outstanding_amount" in billing.columns:
        top = billing.groupby("client_name")["outstanding_amount"].sum().nlargest(5)
        top_out_text = " | ".join([f"{cl}: Rs {amt:,.0f}" for cl, amt in top.items()])

    prompt = f"""You are Permaweld's Financial AI Analyst.

CURRENT FINANCIAL STATUS:
- Total Outstanding: Rs {total_outstanding:,.0f}
- Pending Invoices: {pending_count} | Amount: Rs {pending_amt:,.0f}
- Critical Outstanding (360+ days): Rs {critical_amt:,.0f}
- Avg Monthly Revenue: Rs {monthly_avg:,.0f}
- Pending Tender PO Value: Rs {pending_po_val:,.0f}

TOP OUTSTANDING CLIENTS: {top_out_text}

Predict for next {body.months_ahead} month(s):
1. EXPECTED COLLECTIONS: Rs X — from which clients
2. CASH FLOW STATUS: Surplus or Deficit?
3. RISK ASSESSMENT: Critical payments to watch
4. CRITICAL ACTIONS: What must be done immediately?
5. MONTH END PREDICTION: Overall financial health

Be specific with Rs amounts. English response."""

    prediction = ask_claude(prompt)
    return {
        "months_ahead": body.months_ahead,
        "total_outstanding": total_outstanding,
        "pending_count": pending_count,
        "critical_amt": critical_amt,
        "monthly_avg": monthly_avg,
        "prediction": prediction,
    }


def _suggest_pricing(body: PricingRequest) -> dict:
    from utils.ai_helper import ask_claude

    sales_reg, tender_df, billing = _load_data()

    client_rev = 0.0
    client_tx = 0
    if "client_name" in sales_reg.columns and "gross_total" in sales_reg.columns:
        cl_df = sales_reg[sales_reg["client_name"] == body.client_name]
        client_tx = len(cl_df)
        client_rev = float(pd.to_numeric(cl_df["gross_total"], errors="coerce").sum())

    client_tenders = pd.DataFrame()
    if not tender_df.empty and "client_name" in tender_df.columns:
        client_tenders = tender_df[tender_df["client_name"] == body.client_name]

    pay_status = "unknown"
    if not billing.empty and "client_name" in billing.columns and "payment_status" in billing.columns:
        cl_bill = billing[billing["client_name"] == body.client_name]
        if not cl_bill.empty:
            pay_status = cl_bill["payment_status"].value_counts().idxmax()

    avg_tender_val = 0.0
    if not tender_df.empty and "tender_value" in tender_df.columns:
        avg_tender_val = float(pd.to_numeric(tender_df["tender_value"], errors="coerce").mean())

    prompt = f"""You are Permaweld's AI Pricing Strategist with 36 years of industrial experience.

NEW TENDER DETAILS:
- Client: {body.client_name}
- Service Type: {body.service_type}
- Scope: {body.scope_details}
- Target Margin: {body.target_margin}%

CLIENT HISTORY:
- Past Transactions: {client_tx}
- Total Revenue from Client: Rs {client_rev:,.0f}
- Past Tenders with Client: {len(client_tenders)}
- Payment Behavior: {pay_status}

MARKET DATA:
- Average Tender Value (company): Rs {avg_tender_val:,.0f}

Provide PRICING STRATEGY:
1. RECOMMENDED QUOTE: Rs X (breakdown: Material + Labor + Overhead + Margin = Total)
2. MINIMUM ACCEPTABLE: Rs X (floor price)
3. OPTIMAL PRICE: Rs X (best win probability + good margin)
4. PAYMENT TERMS: Based on client payment history
5. WIN PROBABILITY at suggested price: X%
6. KEY JUSTIFICATION: Why this price?

Be very specific with Rs amounts. English response."""

    suggestion = ask_claude(prompt)
    return {
        "client": body.client_name,
        "service": body.service_type,
        "client_pay": pay_status,
        "target_margin": f"{body.target_margin}%",
        "suggestion": suggestion,
    }


@router.post("/tender-win")
async def tender_win(body: TenderWinRequest):
    return await run_in_threadpool(_predict_tender_win, body)


@router.post("/cash-flow")
async def cash_flow(body: CashFlowRequest):
    return await run_in_threadpool(_predict_cash_flow, body)


@router.post("/pricing")
async def pricing(body: PricingRequest):
    return await run_in_threadpool(_suggest_pricing, body)
