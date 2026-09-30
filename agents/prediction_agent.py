"""
Permaweld Prediction Agent — Fixed Version
Real Excel data se — no database needed
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import pandas as pd
from utils.ai_helper import ask_claude

# ── Module level cache ────────────────────────────────────────
_data_cache = {}

def _load_all_data():
    global _data_cache
    if _data_cache:
        return _data_cache

    # Sales 23-24
    try:
        import streamlit as st
        from login_dashboard import _load_register, _load_salesperson
        sales_reg = _load_register()
        sp_df     = _load_salesperson()
    except:
        sales_reg = pd.DataFrame()
        sp_df     = pd.DataFrame()
        try:
            xl = pd.ExcelFile(r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk1_sales\sales_data.xlsx")
            if "Sales 23-24" in xl.sheet_names:
                sales_reg = xl.parse("Sales 23-24", header=3)
                sales_reg.columns = [str(c).strip() for c in sales_reg.columns]
                sales_reg.dropna(how="all", inplace=True)
                for c in sales_reg.columns:
                    cl = c.lower().strip()
                    if cl == "client name":   sales_reg.rename(columns={c:"client_name"}, inplace=True)
                    elif cl == "consignee":   sales_reg.rename(columns={c:"product"},     inplace=True)
                    elif cl == "gross total": sales_reg.rename(columns={c:"gross_total"},  inplace=True)
                if "client_name" in sales_reg.columns:
                    sales_reg = sales_reg[sales_reg["client_name"].notna()]
                    sales_reg = sales_reg[~sales_reg["client_name"].astype(str).str.lower().str.strip().isin(
                        ["grand total","total","date","client name","consignee"]
                    )]
                if "gross_total" in sales_reg.columns:
                    sales_reg["gross_total"] = pd.to_numeric(sales_reg["gross_total"], errors="coerce")
                if "date" in sales_reg.columns:
                    sales_reg["date"] = pd.to_datetime(sales_reg["date"], errors="coerce")
        except: pass

    # Billing
    billing = pd.DataFrame()
    try:
        from agents.accounts_agent import _load_billing
        billing = _load_billing()
    except:
        try:
            from utils.billing_loader import load_billing
            billing = load_billing()
        except: pass

    # Outstanding
    out_df = pd.DataFrame()
    try:
        from utils.outstanding_loader import load_outstanding
        out_data = load_outstanding()
        out_df   = out_data.get("sheet1", pd.DataFrame())
    except: pass

    # Tender
    tender_df = pd.DataFrame()
    try:
        from utils.tender_loader import load_tender_data
        td = load_tender_data()
        frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
        if frames: tender_df = pd.concat(frames, ignore_index=True)
    except: pass

    # Stock
    stock_summ = {}
    try:
        from utils.stock_loader import get_stock_summary
        stock_summ = get_stock_summary()
    except: pass

    _data_cache = {
        "sales":   sales_reg,
        "sp":      sp_df,
        "billing": billing,
        "out":     out_df,
        "tender":  tender_df,
        "stock":   stock_summ,
    }
    return _data_cache


class PredictionAgent:
    def __init__(self):
        self.name = "Prediction Agent"

    def _get_rag(self):
        try:
            from rag_manager import get_rag_manager
            return get_rag_manager()
        except:
            return None

    # ══════════════════════════════════════════════════════
    # FEATURE 1 — TENDER WIN PREDICTION
    # ══════════════════════════════════════════════════════
    def predict_tender_win(self, client_name: str, tender_value: float,
                           product_type: str, competition: str = "medium") -> dict:
        data      = _load_all_data()
        sales_reg = data["sales"]
        tender_df = data["tender"]

        # Sales history
        total_tx  = len(sales_reg)
        client_tx = len(sales_reg[sales_reg["client_name"]==client_name]) if "client_name" in sales_reg.columns else 0
        client_rev= 0
        if "client_name" in sales_reg.columns and "gross_total" in sales_reg.columns:
            cl_df = sales_reg[sales_reg["client_name"]==client_name]
            client_rev = pd.to_numeric(cl_df["gross_total"], errors="coerce").sum()

        # Tender history
        total_tenders = len(tender_df)
        po_received   = 0
        if "po_status" in tender_df.columns:
            po_received = len(tender_df[tender_df["po_status"].astype(str).str.lower().str.contains("order received|received", na=False)])
        win_rate = po_received/total_tenders*100 if total_tenders > 0 else 0

        # Client tender history
        client_tenders = pd.DataFrame()
        if not tender_df.empty and "client_name" in tender_df.columns:
            client_tenders = tender_df[tender_df["client_name"]==client_name]

        # Top clients revenue
        top_clients = ""
        if "client_name" in sales_reg.columns and "gross_total" in sales_reg.columns:
            top = sales_reg.groupby("client_name")["gross_total"].sum().nlargest(5)
            top_clients = " | ".join([f"{cl}: Rs {rv:,.0f}" for cl,rv in top.items()])

        # RAG context
        rag_ctx = ""
        try:
            rag = self._get_rag()
            if rag: rag_ctx = rag.retrieve(f"tender win {client_name} {product_type}")
        except: pass

        prompt = f"""You are Permaweld's AI Tender Analyst with 36 years of experience.

COMPANY PERFORMANCE:
- Overall PO Win Rate: {win_rate:.1f}% ({po_received}/{total_tenders} tenders)
- Total Sales Transactions: {total_tx}
- Top 5 Revenue Clients: {top_clients}

CLIENT "{client_name}" HISTORY:
- Past Transactions: {client_tx}
- Total Revenue from Client: Rs {client_rev:,.0f}
- Past Tenders: {len(client_tenders)}

NEW TENDER:
- Client: {client_name}
- Value: Rs {tender_value:,.0f}
- Product/Service: {product_type}
- Competition: {competition}

{f"SIMILAR TENDERS (RAG): {rag_ctx}" if rag_ctx else ""}

Analyze and provide:
1. WIN PROBABILITY: X% (be specific)
2. KEY STRENGTHS: Why will we win?
3. RISK FACTORS: What could go wrong?
4. RECOMMENDATIONS: How to increase win chances?
5. SUGGESTED STRATEGY: How to approach this tender?

Be specific with numbers. English response."""

        analysis = ask_claude(prompt)
        return {
            "client":         client_name,
            "tender_value":   tender_value,
            "product":        product_type,
            "overall_rate":   f"{win_rate:.1f}%",
            "client_history": f"{client_tx} transactions | Rs {client_rev:,.0f}",
            "analysis":       analysis
        }

    # ══════════════════════════════════════════════════════
    # FEATURE 2 — CASH FLOW PREDICTION
    # ══════════════════════════════════════════════════════
    def predict_cash_flow(self, months_ahead: int = 1) -> dict:
        data    = _load_all_data()
        billing = data["billing"]
        out_df  = data["out"]
        tender  = data["tender"]
        sales   = data["sales"]

        # Billing metrics
        total_outstanding = 0
        pending_amt       = 0
        pending_count     = 0
        if not billing.empty:
            if "outstanding_amount" in billing.columns:
                total_outstanding = pd.to_numeric(billing["outstanding_amount"], errors="coerce").sum()
            if "payment_status" in billing.columns:
                pend = billing[billing["payment_status"].astype(str).str.lower().isin(["pending","Pending"])]
                pending_count = len(pend)
                if "outstanding_amount" in pend.columns:
                    pending_amt = pd.to_numeric(pend["outstanding_amount"], errors="coerce").sum()

        # Outstanding aging
        critical_amt = 0
        if not out_df.empty:
            if "aging_category" in out_df.columns and "total_outstanding" in out_df.columns:
                crit = out_df[out_df["aging_category"].str.contains("Critical", na=False)]
                critical_amt = pd.to_numeric(crit["total_outstanding"], errors="coerce").sum()

        # Tender pending PO value
        pending_po_val = 0
        if not tender.empty and "po_status" in tender.columns and "tender_value" in tender.columns:
            pending_po = tender[~tender["po_status"].astype(str).str.lower().str.contains("order received|received", na=False)]
            pending_po_val = pd.to_numeric(pending_po["tender_value"], errors="coerce").sum()

        # Monthly revenue trend
        monthly_avg = 0
        if not sales.empty and "date" in sales.columns and "gross_total" in sales.columns:
            sales2 = sales.copy()
            sales2["month"] = sales2["date"].dt.to_period("M")
            monthly = sales2.groupby("month")["gross_total"].sum()
            monthly_avg = monthly.mean() if not monthly.empty else 0

        # Top outstanding clients
        top_out_text = ""
        if not billing.empty and "client_name" in billing.columns and "outstanding_amount" in billing.columns:
            top = billing.groupby("client_name")["outstanding_amount"].sum().nlargest(5)
            top_out_text = " | ".join([f"{cl}: Rs {amt:,.0f}" for cl,amt in top.items()])

        rag_ctx = ""
        try:
            rag = self._get_rag()
            if rag: rag_ctx = rag.retrieve("payment collection cash flow outstanding")
        except: pass

        prompt = f"""You are Permaweld's Financial AI Analyst.

CURRENT FINANCIAL STATUS:
- Total Outstanding: Rs {total_outstanding:,.0f}
- Pending Invoices: {pending_count} | Amount: Rs {pending_amt:,.0f}
- Critical Outstanding (360+ days): Rs {critical_amt:,.0f}
- Avg Monthly Revenue: Rs {monthly_avg:,.0f}
- Pending Tender PO Value: Rs {pending_po_val:,.0f}

TOP OUTSTANDING CLIENTS: {top_out_text}

{f"HISTORICAL CONTEXT: {rag_ctx}" if rag_ctx else ""}

Predict for next {months_ahead} month(s):
1. EXPECTED COLLECTIONS: Rs X — from which clients
2. CASH FLOW STATUS: Surplus or Deficit?
3. RISK ASSESSMENT: Critical payments to watch
4. CRITICAL ACTIONS: What must be done immediately?
5. MONTH END PREDICTION: Overall financial health

Be specific with Rs amounts. English response."""

        prediction = ask_claude(prompt)
        return {
            "months_ahead":      months_ahead,
            "total_outstanding": total_outstanding,
            "pending_count":     pending_count,
            "critical_amt":      critical_amt,
            "monthly_avg":       monthly_avg,
            "prediction":        prediction
        }

    # ══════════════════════════════════════════════════════
    # FEATURE 3 — BEST PRICING
    # ══════════════════════════════════════════════════════
    def suggest_best_pricing(self, client_name: str, service_type: str,
                              scope_details: str, target_margin: float = 30.0) -> dict:
        data      = _load_all_data()
        sales_reg = data["sales"]
        tender_df = data["tender"]
        billing   = data["billing"]

        # Client sales history
        client_rev = 0
        client_tx  = 0
        if "client_name" in sales_reg.columns and "gross_total" in sales_reg.columns:
            cl_df      = sales_reg[sales_reg["client_name"]==client_name]
            client_tx  = len(cl_df)
            client_rev = pd.to_numeric(cl_df["gross_total"], errors="coerce").sum()

        # Client tender history
        client_tenders = pd.DataFrame()
        if not tender_df.empty and "client_name" in tender_df.columns:
            client_tenders = tender_df[tender_df["client_name"]==client_name]

        # Client payment behavior
        pay_status = "unknown"
        if not billing.empty and "client_name" in billing.columns and "payment_status" in billing.columns:
            cl_bill = billing[billing["client_name"]==client_name]
            if not cl_bill.empty:
                pay_status = cl_bill["payment_status"].value_counts().idxmax()

        # Average tender value
        avg_tender_val = 0
        if not tender_df.empty and "tender_value" in tender_df.columns:
            avg_tender_val = pd.to_numeric(tender_df["tender_value"], errors="coerce").mean()

        rag_ctx = ""
        try:
            rag = self._get_rag()
            if rag: rag_ctx = rag.retrieve(f"pricing quote {service_type} {client_name}")
        except: pass

        prompt = f"""You are Permaweld's AI Pricing Strategist with 36 years of industrial experience.

NEW TENDER DETAILS:
- Client: {client_name}
- Service Type: {service_type}
- Scope: {scope_details}
- Target Margin: {target_margin}%

CLIENT HISTORY:
- Past Transactions: {client_tx}
- Total Revenue from Client: Rs {client_rev:,.0f}
- Past Tenders with Client: {len(client_tenders)}
- Payment Behavior: {pay_status}

MARKET DATA:
- Average Tender Value (company): Rs {avg_tender_val:,.0f}

{f"SIMILAR PRICING: {rag_ctx}" if rag_ctx else ""}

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
            "client":        client_name,
            "service":       service_type,
            "avg_margin":    f"{target_margin:.1f}%",
            "client_pay":    pay_status,
            "target_margin": f"{target_margin}%",
            "suggestion":    suggestion
        }


if __name__ == "__main__":
    agent = PredictionAgent()
    print("\n=== TENDER WIN PREDICTION ===")
    r1 = agent.predict_tender_win("Demo Customer 03", 500000, "OMEGA", "medium")
    print(r1["analysis"])

    print("\n=== CASH FLOW PREDICTION ===")
    r2 = agent.predict_cash_flow(months_ahead=1)
    print(r2["prediction"])