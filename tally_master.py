"""
Permaweld Tally Master Intelligence Engine
Aggregates all Tally Excel exports → analytics layer → AI query interface

Data sources (data/tally_exports/):
  tally_sales.xlsx       — Sales / Proforma Invoice Register
  tally_purchases.xlsx   — Purchase Register
  tally_stock.xlsx       — Stock Summary (closing balance)
  tally_outstanding.xlsx — Bills Receivable

Usage:
  from tally_master import ask_tally_ai, load_all_tally_data
"""
import sys
sys.path.insert(0, "C:\\Users\\rajpu\\Desktop\\permaweld_ai")

import os
import pandas as pd
from datetime import datetime, timedelta

TALLY_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai\data\tally_exports"

SALES_FILE       = os.path.join(TALLY_DIR, "tally_sales.xlsx")
PURCHASE_FILE    = os.path.join(TALLY_DIR, "tally_purchases.xlsx")
STOCK_FILE       = os.path.join(TALLY_DIR, "tally_stock.xlsx")
OUTSTANDING_FILE = os.path.join(TALLY_DIR, "tally_outstanding.xlsx")

_CACHE: dict = {}
_CACHE_TIME  = None
_CACHE_TTL   = 300  # seconds


# ════════════════════════════════════════════════════════════
# LOADERS
# ════════════════════════════════════════════════════════════

def _find_header_row(df_raw, keywords):
    """Find row index where all keywords appear"""
    for i, row in df_raw.iterrows():
        vals = [str(v).strip().lower() for v in row.values if pd.notna(v)]
        if all(any(kw in v for v in vals) for kw in keywords):
            return i
    return 3


def _load_sales() -> pd.DataFrame:
    if not os.path.exists(SALES_FILE):
        return pd.DataFrame()
    try:
        raw  = pd.read_excel(SALES_FILE, header=None)
        hrow = _find_header_row(raw, ["date", "particulars"])
        df   = pd.read_excel(SALES_FILE, header=hrow)
        df.columns = [str(c).strip() for c in df.columns]
        df.dropna(how="all", inplace=True)

        rename = {}
        for c in df.columns:
            cl = c.lower().strip()
            if cl == "date":             rename[c] = "date"
            elif cl == "particulars":    rename[c] = "party"
            elif "vch no" in cl:         rename[c] = "voucher_no"
            elif cl in ("vch type", "voucher type"): rename[c] = "vch_type"
            elif cl == "debit":          rename[c] = "debit"
            elif cl == "credit":         rename[c] = "credit"
            elif "amount" in cl or "value" in cl or "net total" in cl or "gross" in cl:
                if "amount" not in rename.values():
                    rename[c] = "amount"
        df.rename(columns=rename, inplace=True)

        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"], errors="coerce")
            df = df[df["date"].notna()]

        if "vch_type" in df.columns:
            df = df[df["vch_type"].astype(str).str.upper().str.contains("SALES|INVOICE", na=False)]

        if "party" in df.columns:
            df = df[df["party"].notna()]
            df = df[~df["party"].astype(str).str.lower().str.contains(
                r"^total|grand|nan|particulars|^$", na=False, regex=True)]

        # Derive amount
        if "amount" not in df.columns:
            if "debit" in df.columns:
                df["amount"] = pd.to_numeric(df["debit"], errors="coerce").fillna(0)
            elif "credit" in df.columns:
                df["amount"] = pd.to_numeric(df["credit"], errors="coerce").fillna(0)
        else:
            df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0)

        df = df[df["amount"] > 0]
        df.reset_index(drop=True, inplace=True)
        return df
    except Exception as e:
        print(f"Sales load error: {e}")
        return pd.DataFrame()


def _load_purchases() -> pd.DataFrame:
    if not os.path.exists(PURCHASE_FILE):
        return pd.DataFrame()
    try:
        raw  = pd.read_excel(PURCHASE_FILE, header=None)
        hrow = _find_header_row(raw, ["date", "particulars"])
        df   = pd.read_excel(PURCHASE_FILE, header=hrow)
        df.columns = [str(c).strip() for c in df.columns]
        df.dropna(how="all", inplace=True)

        rename = {}
        for c in df.columns:
            cl = c.lower().strip()
            if cl == "date":                rename[c] = "date"
            elif cl == "particulars":       rename[c] = "vendor"
            elif "vch no" in cl:            rename[c] = "voucher_no"
            elif cl in ("vch type","voucher type"): rename[c] = "vch_type"
            elif cl == "debit":             rename[c] = "debit"
            elif cl == "credit":            rename[c] = "credit"
            elif "amount" in cl or "value" in cl:
                if "amount" not in rename.values():
                    rename[c] = "amount"
        df.rename(columns=rename, inplace=True)

        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"], errors="coerce")
            df = df[df["date"].notna()]

        if "vch_type" in df.columns:
            df = df[df["vch_type"].astype(str).str.upper().str.contains("PURCHASE", na=False)]

        if "vendor" in df.columns:
            df = df[df["vendor"].notna()]
            df = df[~df["vendor"].astype(str).str.lower().str.contains(
                r"^total|grand|nan|particulars|^$", na=False, regex=True)]

        if "amount" not in df.columns:
            if "credit" in df.columns:
                df["amount"] = pd.to_numeric(df["credit"], errors="coerce").fillna(0)
            elif "debit" in df.columns:
                df["amount"] = pd.to_numeric(df["debit"], errors="coerce").fillna(0)
        else:
            df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0)

        df = df[df["amount"] > 0]
        df.reset_index(drop=True, inplace=True)
        return df
    except Exception as e:
        print(f"Purchase load error: {e}")
        return pd.DataFrame()


def _load_stock() -> pd.DataFrame:
    if not os.path.exists(STOCK_FILE):
        return pd.DataFrame()
    try:
        raw     = pd.read_excel(STOCK_FILE, header=None)
        records = []
        category = ""
        for i, row in raw.iterrows():
            if i < 6:
                continue
            col_a = str(row.iloc[0]).strip() if pd.notna(row.iloc[0]) else ""
            col_b = row.iloc[1] if len(row) > 1 else None
            col_c = row.iloc[2] if len(row) > 2 else None
            col_d = row.iloc[3] if len(row) > 3 else None
            if not col_a:
                continue
            b_empty = pd.isna(col_b) or str(col_b).strip() == ""
            c_empty = pd.isna(col_c) or str(col_c).strip() == ""
            if b_empty and c_empty:
                if not any(ch.isdigit() for ch in col_a[:10]):
                    category = col_a
                continue
            try:
                qty   = float(col_b) if pd.notna(col_b) else 0
                rate  = float(col_c) if pd.notna(col_c) else 0
                value = float(col_d) if pd.notna(col_d) else 0
            except:
                continue
            records.append({"product": col_a, "category": category,
                            "quantity": qty, "rate": rate, "value": value})

        df = pd.DataFrame(records)
        if df.empty:
            return df
        df = df[df["product"].notna()]
        df = df[~df["product"].str.lower().str.contains(
            r"total|grand|particulars|stock summary|closing|^nan$", na=False, regex=True)]
        df = df[df["product"].str.strip() != ""]
        df.reset_index(drop=True, inplace=True)
        return df
    except Exception as e:
        print(f"Stock load error: {e}")
        return pd.DataFrame()


def _load_outstanding() -> pd.DataFrame:
    if not os.path.exists(OUTSTANDING_FILE):
        return pd.DataFrame()
    try:
        raw  = pd.read_excel(OUTSTANDING_FILE, header=None)
        hrow = _find_header_row(raw, ["date", "party"])
        df   = pd.read_excel(OUTSTANDING_FILE, header=hrow)
        df.columns = [str(c).strip() for c in df.columns]
        df.dropna(how="all", inplace=True)

        rename = {}
        for c in df.columns:
            cl = c.lower().strip()
            if cl == "date":                    rename[c] = "bill_date"
            elif "ref" in cl:                   rename[c] = "ref_no"
            elif "party" in cl or "name" in cl: rename[c] = "party"
            elif "pending" in cl:               rename[c] = "pending"
            elif "due" in cl and "on" in cl:    rename[c] = "due_date"
            elif "overdue" in cl:               rename[c] = "overdue_days"
        df.rename(columns=rename, inplace=True)

        for col in ["bill_date", "due_date"]:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors="coerce")

        if "pending" in df.columns:
            df["pending"] = pd.to_numeric(df["pending"], errors="coerce").fillna(0)
            df = df[df["pending"] > 0]

        if "overdue_days" in df.columns:
            df["overdue_days"] = pd.to_numeric(df["overdue_days"], errors="coerce").fillna(0)
        elif "due_date" in df.columns:
            today = pd.Timestamp.now()
            df["overdue_days"] = (today - df["due_date"]).dt.days.clip(lower=0).fillna(0)

        if "party" in df.columns:
            df = df[df["party"].notna()]
            df = df[~df["party"].astype(str).str.lower().str.contains(
                r"total|grand|nan|party|^$", na=False, regex=True)]

        df.reset_index(drop=True, inplace=True)
        return df
    except Exception as e:
        print(f"Outstanding load error: {e}")
        return pd.DataFrame()


# ════════════════════════════════════════════════════════════
# AGGREGATED LOADER
# ════════════════════════════════════════════════════════════

def load_all_tally_data(force_reload: bool = False) -> dict:
    """Load all Tally exports and return as dict of DataFrames"""
    global _CACHE, _CACHE_TIME

    now = datetime.now()
    if (not force_reload and _CACHE and _CACHE_TIME and
            (now - _CACHE_TIME).total_seconds() < _CACHE_TTL):
        return _CACHE

    data = {
        "sales":       _load_sales(),
        "purchases":   _load_purchases(),
        "stock":       _load_stock(),
        "outstanding": _load_outstanding(),
        "loaded_at":   now.strftime("%d-%b-%Y %H:%M"),
        "files": {
            "sales":       os.path.exists(SALES_FILE),
            "purchases":   os.path.exists(PURCHASE_FILE),
            "stock":       os.path.exists(STOCK_FILE),
            "outstanding": os.path.exists(OUTSTANDING_FILE),
        }
    }

    _CACHE      = data
    _CACHE_TIME = now
    return data


# ════════════════════════════════════════════════════════════
# ANALYTICS LAYER
# ════════════════════════════════════════════════════════════

def get_sales_analytics(df: pd.DataFrame) -> dict:
    if df.empty:
        return {}
    out = {
        "total_revenue":     df["amount"].sum() if "amount" in df.columns else 0,
        "total_invoices":    len(df),
        "unique_parties":    df["party"].nunique() if "party" in df.columns else 0,
    }

    if "party" in df.columns and "amount" in df.columns:
        top = df.groupby("party")["amount"].sum().nlargest(10)
        out["top_clients"] = top.reset_index().rename(
            columns={"party": "client", "amount": "revenue"}).to_dict("records")

    if "date" in df.columns and "amount" in df.columns:
        df2 = df.copy()
        df2["month"] = df2["date"].dt.to_period("M").astype(str)
        monthly = df2.groupby("month")["amount"].sum().tail(12)
        out["monthly_revenue"] = monthly.to_dict()

        # Compare last vs previous month within available data range
        latest_date = df2["date"].max()
        last_30  = df2[df2["date"] >= latest_date - timedelta(days=30)]
        prev_30  = df2[(df2["date"] >= latest_date - timedelta(days=60)) &
                        (df2["date"] < latest_date - timedelta(days=30))]
        out["last_30d_revenue"]  = last_30["amount"].sum()
        out["prev_30d_revenue"]  = prev_30["amount"].sum()
        out["data_end_date"]     = latest_date.strftime("%d-%b-%Y")

    return out


def get_purchase_analytics(df: pd.DataFrame) -> dict:
    if df.empty:
        return {}
    out = {
        "total_purchases":  df["amount"].sum() if "amount" in df.columns else 0,
        "total_bills":      len(df),
        "unique_vendors":   df["vendor"].nunique() if "vendor" in df.columns else 0,
    }

    if "vendor" in df.columns and "amount" in df.columns:
        top = df.groupby("vendor")["amount"].sum().nlargest(10)
        out["top_vendors"] = top.reset_index().rename(
            columns={"vendor": "vendor", "amount": "purchase"}).to_dict("records")

    if "date" in df.columns and "amount" in df.columns:
        df2 = df.copy()
        df2["month"] = df2["date"].dt.to_period("M").astype(str)
        monthly = df2.groupby("month")["amount"].sum().tail(12)
        out["monthly_purchases"] = monthly.to_dict()

    return out


def get_outstanding_analytics(df: pd.DataFrame) -> dict:
    if df.empty:
        return {}
    total  = df["pending"].sum() if "pending" in df.columns else 0
    over30 = df[df["overdue_days"] > 30]["pending"].sum() if "overdue_days" in df.columns and "pending" in df.columns else 0
    over90 = df[df["overdue_days"] > 90]["pending"].sum() if "overdue_days" in df.columns and "pending" in df.columns else 0

    top = []
    if "party" in df.columns and "pending" in df.columns:
        t = df.groupby("party")["pending"].sum().nlargest(10)
        top = t.reset_index().to_dict("records")

    return {
        "total_outstanding": total,
        "over_30d":          over30,
        "over_90d":          over90,
        "total_bills":       len(df),
        "top_outstanding":   top,
    }


def get_slow_movers(df_stock: pd.DataFrame, df_sales: pd.DataFrame,
                    threshold_days: int = 90) -> pd.DataFrame:
    """Products in stock but not sold recently — dead inventory risk"""
    if df_stock.empty:
        return pd.DataFrame()

    result = df_stock.copy()

    if not df_sales.empty and "party" in df_sales.columns:
        # We don't have SKU-level sales from register, so flag zero-qty stock
        pass

    # Flag by quantity: qty > 0 but value is high = stuck capital
    if "quantity" in result.columns and "value" in result.columns:
        result = result[result["quantity"] > 0].copy()
        result["risk_score"] = (result["value"] / result["value"].max() * 100).fillna(0)
        result = result.sort_values("value", ascending=False)

    return result.head(20)


def get_fx_simulation(df_purchases: pd.DataFrame,
                      current_rate: float = 84.0,
                      new_rate: float = 89.0) -> dict:
    """Simulate impact of USD rate change on import costs"""
    if df_purchases.empty:
        return {"error": "No purchase data available"}

    total_inr = df_purchases["amount"].sum() if "amount" in df_purchases.columns else 0
    # Assume 40% of purchases are USD-denominated imports (adjust as per business)
    import_pct = 0.40
    import_inr = total_inr * import_pct
    import_usd = import_inr / current_rate

    new_cost_inr    = import_usd * new_rate
    cost_increase   = new_cost_inr - import_inr
    margin_squeeze  = (cost_increase / total_inr * 100) if total_inr > 0 else 0

    return {
        "current_rate":      current_rate,
        "new_rate":          new_rate,
        "total_purchases":   total_inr,
        "import_portion_inr": import_inr,
        "import_usd":        import_usd,
        "new_import_cost_inr": new_cost_inr,
        "cost_increase_inr": cost_increase,
        "margin_squeeze_pct": margin_squeeze,
        "recommendation": (
            "HIGH RISK — review pricing" if margin_squeeze > 5
            else "MODERATE — monitor closely" if margin_squeeze > 2
            else "LOW IMPACT"
        )
    }


def get_working_capital(data: dict) -> dict:
    df_sales = data.get("sales", pd.DataFrame())
    df_pur   = data.get("purchases", pd.DataFrame())
    df_stock = data.get("stock", pd.DataFrame())
    df_out   = data.get("outstanding", pd.DataFrame())

    revenue   = df_sales["amount"].sum() if not df_sales.empty and "amount" in df_sales.columns else 0
    purchases = df_pur["amount"].sum()   if not df_pur.empty   and "amount" in df_pur.columns else 0
    stock_val = df_stock["value"].sum()  if not df_stock.empty and "value" in df_stock.columns else 0
    rec       = df_out["pending"].sum()  if not df_out.empty   and "pending" in df_out.columns else 0

    payables_est    = purchases * 0.25
    net_wc          = stock_val + rec - payables_est
    daily_rev       = revenue / 365 if revenue > 0 else 1
    dso             = rec / daily_rev
    inv_turns       = revenue / stock_val if stock_val > 0 else 0
    days_inventory  = 365 / inv_turns if inv_turns > 0 else 0
    cash_cycle      = days_inventory + dso - 30

    purchase_ratio  = purchases / revenue * 100 if revenue > 0 else 0

    return {
        "revenue":            revenue,
        "purchases":          purchases,
        "purchase_ratio_pct": purchase_ratio,
        "stock_value":        stock_val,
        "receivables":        rec,
        "payables_est":       payables_est,
        "net_working_capital": net_wc,
        "dso_days":           dso,
        "inventory_turns":    inv_turns,
        "days_inventory":     days_inventory,
        "cash_conversion_cycle": cash_cycle,
        "gross_margin_est":   ((revenue - purchases) / revenue * 100) if revenue > 0 else 0,
    }


# ════════════════════════════════════════════════════════════
# AI CONTEXT BUILDER
# ════════════════════════════════════════════════════════════

def build_comprehensive_context(data: dict) -> str:
    """Build full business intelligence context string for AI"""
    lines = [
        "PERMAWELD PVT LTD — TALLY BUSINESS INTELLIGENCE",
        f"Data as of: {data.get('loaded_at', 'Unknown')}",
        ""
    ]

    # Files available
    files = data.get("files", {})
    lines.append(f"Available data: {', '.join(k for k,v in files.items() if v)}")
    lines.append("")

    # Sales
    df_s = data.get("sales", pd.DataFrame())
    if not df_s.empty:
        sa = get_sales_analytics(df_s)
        lines += [
            "=== SALES OVERVIEW ===",
            f"Total Revenue:    Rs {sa.get('total_revenue',0):,.0f}",
            f"Total Invoices:   {sa.get('total_invoices',0)}",
            f"Unique Clients:   {sa.get('unique_parties',0)}",
            f"Last 30d Revenue: Rs {sa.get('last_30d_revenue',0):,.0f}",
            f"Prev 30d Revenue: Rs {sa.get('prev_30d_revenue',0):,.0f}",
            "",
        ]
        if sa.get("top_clients"):
            lines.append("TOP CLIENTS BY REVENUE:")
            for r in sa["top_clients"][:10]:
                lines.append(f"  {r['client']:40s}  Rs {r['revenue']:>12,.0f}")
            lines.append("")

        if sa.get("monthly_revenue"):
            lines.append("MONTHLY REVENUE (last 12 months):")
            for m, v in list(sa["monthly_revenue"].items())[-12:]:
                lines.append(f"  {m}  Rs {v:>12,.0f}")
            lines.append("")

    # Purchases
    df_p = data.get("purchases", pd.DataFrame())
    if not df_p.empty:
        pa = get_purchase_analytics(df_p)
        lines += [
            "=== PURCHASE OVERVIEW ===",
            f"Total Purchases:  Rs {pa.get('total_purchases',0):,.0f}",
            f"Total Bills:      {pa.get('total_bills',0)}",
            f"Unique Vendors:   {pa.get('unique_vendors',0)}",
            "",
        ]
        if pa.get("top_vendors"):
            lines.append("TOP VENDORS BY PURCHASE:")
            for r in pa["top_vendors"][:10]:
                lines.append(f"  {r['vendor']:40s}  Rs {r['purchase']:>12,.0f}")
            lines.append("")

    # Stock
    df_st = data.get("stock", pd.DataFrame())
    if not df_st.empty:
        total_val = df_st["value"].sum() if "value" in df_st.columns else 0
        oos_count = len(df_st[df_st["quantity"] <= 0]) if "quantity" in df_st.columns else 0
        lines += [
            "=== STOCK OVERVIEW ===",
            f"Total Products:   {len(df_st)}",
            f"Total Stock Value: Rs {total_val:,.0f}",
            f"Out of Stock:     {oos_count} products",
            "",
        ]

        if "category" in df_st.columns and "value" in df_st.columns:
            cat = df_st.groupby("category")["value"].sum().sort_values(ascending=False)
            lines.append("STOCK BY CATEGORY:")
            for cat_name, val in cat.items():
                if str(cat_name).strip():
                    lines.append(f"  {str(cat_name):40s}  Rs {val:>12,.0f}")
            lines.append("")

        if "value" in df_st.columns:
            top_stock = df_st.nlargest(10, "value")[["product", "quantity", "rate", "value"]]
            lines.append("TOP 10 PRODUCTS BY STOCK VALUE:")
            for _, r in top_stock.iterrows():
                lines.append(f"  {str(r['product'])[:40]:40s}  Qty:{r['quantity']:>6.0f}  Rs {r['value']:>12,.0f}")
            lines.append("")

    # Outstanding
    df_o = data.get("outstanding", pd.DataFrame())
    if not df_o.empty:
        oa = get_outstanding_analytics(df_o)
        lines += [
            "=== OUTSTANDING RECEIVABLES ===",
            f"Total Outstanding: Rs {oa.get('total_outstanding',0):,.0f}",
            f"Over 30 days:      Rs {oa.get('over_30d',0):,.0f}",
            f"Over 90 days:      Rs {oa.get('over_90d',0):,.0f}",
            f"Total Bills:       {oa.get('total_bills',0)}",
            "",
        ]
        if oa.get("top_outstanding"):
            lines.append("TOP OUTSTANDING PARTIES:")
            for r in oa["top_outstanding"][:10]:
                lines.append(f"  {str(r.get('party',''))[:40]:40s}  Rs {r.get('pending',0):>12,.0f}")
            lines.append("")

    # Working Capital
    wc = get_working_capital(data)
    if wc.get("revenue", 0) > 0:
        lines += [
            "=== WORKING CAPITAL ===",
            f"Revenue:           Rs {wc['revenue']:,.0f}",
            f"Purchases:         Rs {wc['purchases']:,.0f} ({wc['purchase_ratio_pct']:.1f}% of revenue)",
            f"Gross Margin Est:  {wc['gross_margin_est']:.1f}%",
            f"Stock Value:       Rs {wc['stock_value']:,.0f}",
            f"Receivables:       Rs {wc['receivables']:,.0f}",
            f"Net Working Cap:   Rs {wc['net_working_capital']:,.0f}",
            f"DSO (days):        {wc['dso_days']:.0f}",
            f"Days Inventory:    {wc['days_inventory']:.0f}",
            f"Cash Cycle (days): {wc['cash_conversion_cycle']:.0f}",
            "",
        ]

    return "\n".join(lines)


# ════════════════════════════════════════════════════════════
# AI QUERY ENGINE
# ════════════════════════════════════════════════════════════

def ask_tally_ai(query: str, history: list = None) -> str:
    """Query Claude AI with full Tally business context"""
    try:
        from utils.ai_helper import ask_claude
    except Exception as e:
        return f"AI helper not available: {e}"

    data    = load_all_tally_data()
    context = build_comprehensive_context(data)

    history_text = ""
    if history:
        recent = history[-6:]  # last 3 exchanges
        history_text = "\n".join(
            f"{'User' if m['role']=='user' else 'AI'}: {m['content']}"
            for m in recent
        )

    prompt = f"""BUSINESS DATA:
{context}

{'CONVERSATION HISTORY:' + chr(10) + history_text + chr(10) if history_text else ''}
CURRENT QUESTION: {query}

Answer in 2–4 sentences with specific numbers from the data. Be direct and actionable.
If data is missing for this question, say so clearly."""

    system = (
        "You are a sharp business intelligence assistant for Permaweld Pvt Ltd, "
        "a welding products and services company in Karnataka, India. "
        "Answer only from the data provided. Give specific numbers. "
        "Be concise and actionable. Always respond in English only."
    )

    return ask_claude(prompt, system=system)


# ════════════════════════════════════════════════════════════
# QUICK INSIGHT CARDS
# ════════════════════════════════════════════════════════════

def get_business_health(data: dict) -> dict:
    """Calculate business health score from Tally data"""
    score  = 100
    alerts = []

    wc = get_working_capital(data)
    oa = get_outstanding_analytics(data.get("outstanding", pd.DataFrame()))

    if wc.get("dso_days", 0) > 60:
        score -= 15
        alerts.append(f"DSO is {wc['dso_days']:.0f} days — collections are slow")
    if wc.get("days_inventory", 0) > 90:
        score -= 10
        alerts.append(f"Inventory is stuck for {wc['days_inventory']:.0f} days")
    if wc.get("gross_margin_est", 0) < 20:
        score -= 15
        alerts.append(f"Gross margin is only {wc['gross_margin_est']:.1f}% — check pricing")
    if oa.get("over_90d", 0) > oa.get("total_outstanding", 1) * 0.3:
        score -= 20
        alerts.append("30%+ of receivables are over 90 days — critical collection risk")
    if wc.get("purchase_ratio_pct", 0) > 75:
        score -= 10
        alerts.append(f"Purchases are {wc['purchase_ratio_pct']:.0f}% of revenue — margin pressure")

    if score >= 80:   status = "Healthy"
    elif score >= 60: status = "Watch"
    elif score >= 40: status = "Caution"
    else:             status = "Critical"

    return {"score": max(score, 0), "status": status, "alerts": alerts}


QUICK_QUESTIONS = [
    "Which clients have highest outstanding amount?",
    "What is our total revenue and top 5 clients?",
    "Which products are low on stock or out of stock?",
    "What is our gross margin estimate?",
    "Which bills are overdue by more than 60 days?",
    "Who are our top 5 vendors by purchase value?",
    "What is our cash conversion cycle?",
    "Which stock category has highest inventory value?",
    "Compare last 30 days revenue vs previous 30 days",
    "What is the working capital position?",
]


if __name__ == "__main__":
    print("=== Tally Master Intelligence Test ===\n")
    d = load_all_tally_data()
    for k, v in d["files"].items():
        print(f"  {k}: {'✅' if v else '❌ missing'}")
    print()
    ctx = build_comprehensive_context(d)
    print(ctx[:1500])
    print("\n=== AI Test ===")
    ans = ask_tally_ai("What is our overall business health?")
    print(ans)
