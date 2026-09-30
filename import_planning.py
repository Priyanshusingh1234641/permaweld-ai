"""
Permaweld Phase 5, 6, 7
- Contribution & Import Intelligence
- Import Planning Engine
- Capital Allocation Model
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import os
import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime
from utils.ai_helper import ask_claude

DB_PATH = r"C:\Users\rajpu\Desktop\permaweld_ai\data\permaweld.db"


def get_connection():
    return sqlite3.connect(DB_PATH)


def query_db(sql: str, params=()) -> pd.DataFrame:
    conn = get_connection()
    try:
        return pd.read_sql_query(sql, conn, params=params)
    except:
        return pd.DataFrame()
    finally:
        conn.close()


def get_usd_rate() -> float:
    try:
        fx = query_db("SELECT rate_inr FROM fx_rates ORDER BY id DESC LIMIT 1")
        return float(fx["rate_inr"].iloc[0]) if not fx.empty else 96.13
    except:
        return 96.13


# Batch 4 (next-app migration) addition — every function in this module
# reads the SQLite `stock` table (data/permaweld.db), which is a separate,
# periodically-imported snapshot, NOT the same live Excel source
# utils/stock_loader.py's /api/stock/* endpoints read. This table was
# found to be ~107 days stale in a prior audit
# (INVENTORY_AGENT_CAPABILITY_REPORT.md); this helper exposes that table's
# own last_updated column so the frontend can label freshness honestly and
# accurately rather than a hardcoded snapshot date that would silently go
# wrong the moment the table is ever refreshed. Read-only, single MAX()
# query — no existing calculation in this file is touched.
def get_stock_table_last_updated() -> str | None:
    try:
        df = query_db("SELECT MAX(last_updated) AS last_updated FROM stock")
        if df.empty or df["last_updated"].iloc[0] is None:
            return None
        return str(df["last_updated"].iloc[0])
    except Exception:
        return None


# ════════════════════════════════════════════════════════════
# PHASE 5 — SALES VELOCITY & STOCK ANALYSIS
# ════════════════════════════════════════════════════════════
def get_sales_velocity() -> pd.DataFrame:
    """Calculate sales velocity for each product category"""
    # Get stock data
    stock = query_db("""
        SELECT product_name, category, closing_bal, rate, value
        FROM stock
        WHERE closing_bal > 0
        ORDER BY value DESC
    """)

    if stock.empty:
        return pd.DataFrame()

    # Calculate velocity score based on stock value
    # Higher value products = more important
    total_value = stock["value"].sum()
    stock["value_share"]    = (stock["value"] / total_value * 100).round(2)
    stock["velocity_score"] = pd.qcut(stock["value"], q=4,
                                       labels=["Slow","Medium","Fast","Very Fast"],
                                       duplicates="drop")

    # Days of stock remaining (estimated)
    # Assume monthly consumption = 10% of stock value
    stock["monthly_consumption"] = stock["value"] * 0.10
    stock["days_remaining"]      = (stock["closing_bal"] / (stock["closing_bal"] * 0.10 + 0.001) * 30).round(0)
    stock["days_remaining"]      = stock["days_remaining"].clip(0, 365)

    return stock


def get_stock_aging_analysis() -> pd.DataFrame:
    """Identify fast, slow, and dead stock"""
    stock = query_db("""
        SELECT product_name, category, closing_bal, rate, value
        FROM stock ORDER BY value DESC
    """)

    if stock.empty:
        return pd.DataFrame()

    # Categorize stock
    def categorize_stock(row):
        val = row["value"]
        bal = row["closing_bal"]
        if bal <= 0:       return "Dead/Zero Stock"
        elif bal <= 5:     return "Critical Low"
        elif val >= 50000: return "High Value"
        elif val >= 10000: return "Medium Value"
        else:              return "Low Value"

    stock["status"]   = stock.apply(categorize_stock, axis=1)
    stock["reorder"]  = stock["closing_bal"] <= 5
    stock["priority"] = stock.apply(lambda r: "HIGH" if r["closing_bal"] <= 5 else
                                              "MEDIUM" if r["closing_bal"] <= 20 else "LOW", axis=1)

    return stock


# ════════════════════════════════════════════════════════════
# PHASE 6 — IMPORT PLANNING ENGINE
# ════════════════════════════════════════════════════════════
def generate_import_plan(budget_inr: float = 2000000) -> pd.DataFrame:
    """
    Generate import plan based on:
    - Current stock levels
    - Sales velocity
    - Available budget
    - USD/INR rate
    """
    usd_rate = get_usd_rate()
    budget_usd = budget_inr / usd_rate

    stock = get_stock_aging_analysis()
    if stock.empty:
        return pd.DataFrame()

    # Focus on products that need reordering
    reorder = stock[stock["reorder"] == True].copy()
    critical= stock[stock["status"] == "Critical Low"].copy()
    combined= pd.concat([reorder, critical]).drop_duplicates(subset=["product_name"])

    if combined.empty:
        # If nothing critical, suggest top products
        combined = stock.head(20).copy()

    # Calculate suggested order quantity
    combined["suggested_qty"]   = (combined["closing_bal"] * 3 + 10).round(0)  # 3x buffer
    combined["est_cost_inr"]    = combined["rate"] * combined["suggested_qty"]
    combined["est_cost_usd"]    = (combined["est_cost_inr"] / usd_rate).round(2)
    combined["roi_score"]       = (combined["value"] / (combined["est_cost_inr"] + 1)).round(2)

    # Sort by priority
    priority_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    combined["priority_num"] = combined["priority"].map(priority_order)
    combined = combined.sort_values(["priority_num","value"], ascending=[True, False])

    # Budget allocation
    cumulative_cost = 0
    allocation      = []

    for _, row in combined.iterrows():
        cost = row["est_cost_inr"]
        if cumulative_cost + cost <= budget_inr:
            cumulative_cost += cost
            allocation.append("✅ Include")
        else:
            allocation.append("❌ Over Budget")

    combined["budget_allocation"] = allocation
    combined["cumulative_cost"]   = combined["est_cost_inr"].cumsum().round(0)

    return combined[[
        "product_name","category","closing_bal","priority",
        "suggested_qty","est_cost_inr","est_cost_usd",
        "budget_allocation","status"
    ]]


# ════════════════════════════════════════════════════════════
# PHASE 7 — CAPITAL ALLOCATION MODEL
# ════════════════════════════════════════════════════════════
def allocate_capital(available_capital: float) -> dict:
    """
    Allocate capital scientifically across imports
    Priority factors: stock level, value, category
    """
    usd_rate = get_usd_rate()
    stock    = get_stock_aging_analysis()

    if stock.empty:
        return {"error": "No stock data"}

    # Score each product
    def calculate_score(row):
        score = 0
        # Low stock = high priority
        if row["closing_bal"] <= 0:  score += 100
        elif row["closing_bal"] <= 5: score += 80
        elif row["closing_bal"] <= 20:score += 50
        else:                         score += 10
        # High value = important
        if row["value"] >= 50000:    score += 30
        elif row["value"] >= 10000:  score += 20
        else:                        score += 5
        return score

    stock["priority_score"] = stock.apply(calculate_score, axis=1)
    stock = stock.sort_values("priority_score", ascending=False)

    # Allocate capital
    total_score      = stock["priority_score"].sum()
    stock["allocation_pct"] = (stock["priority_score"] / total_score * 100).round(2)
    stock["allocated_inr"]  = (stock["allocation_pct"] / 100 * available_capital).round(0)
    stock["allocated_usd"]  = (stock["allocated_inr"] / usd_rate).round(2)
    stock["units_possible"] = (stock["allocated_inr"] / (stock["rate"] + 1)).round(0)

    # Summary by category
    cat_summary = stock.groupby("category").agg(
        total_allocated = ("allocated_inr","sum"),
        products        = ("product_name","count"),
        avg_score       = ("priority_score","mean")
    ).reset_index().sort_values("total_allocated", ascending=False)

    return {
        "product_allocation": stock[[
            "product_name","category","closing_bal",
            "priority_score","allocation_pct",
            "allocated_inr","allocated_usd","units_possible"
        ]].head(20),
        "category_summary": cat_summary,
        "total_capital":    available_capital,
        "usd_rate":         usd_rate,
        "budget_usd":       round(available_capital / usd_rate, 2),
    }


def get_fx_impact_analysis(usd_scenarios: list = [90, 95, 96.13, 100, 105]) -> pd.DataFrame:
    """
    Analyze impact of different USD rates on import costs
    Phase 5: FX impact on margins
    """
    stock = query_db("""
        SELECT product_name, category, closing_bal, rate, value
        FROM stock WHERE value > 0
        ORDER BY value DESC LIMIT 20
    """)

    if stock.empty:
        return pd.DataFrame()

    results = []
    for _, row in stock.iterrows():
        row_data = {"product": row["product_name"], "category": row["category"]}
        base_cost = row["value"]

        for scenario in usd_scenarios:
            # Assuming 30% of cost is USD-linked
            fx_impact = base_cost * 0.30 * (scenario - 84.78) / 84.78
            row_data[f"USD@{scenario}"] = round(base_cost + fx_impact, 0)

        results.append(row_data)

    return pd.DataFrame(results)


# ════════════════════════════════════════════════════════════
# AI IMPORT ADVISOR
# ════════════════════════════════════════════════════════════
def get_ai_import_advice(budget: float, import_plan: pd.DataFrame) -> str:
    """AI gives import planning advice"""
    usd_rate = get_usd_rate()
    plan_str = import_plan.head(15).to_string() if not import_plan.empty else "No data"

    prompt = f"""You are Permaweld's Import Planning AI.

Available Budget: Rs {budget:,.0f} (${budget/usd_rate:,.0f} at USD/INR {usd_rate:.2f})
Today: {datetime.now().strftime('%d-%b-%Y')}
USD/INR: {usd_rate:.2f}

IMPORT PLAN DATA:
{plan_str}

Please provide:
1. Top 5 products to import URGENTLY (with reasons)
2. Products to AVOID this month (over-stocked)
3. Budget utilization recommendation
4. FX risk warning if dollar is high
5. One specific actionable recommendation

Be specific with product names and amounts.
Respond in Hinglish."""

    return ask_claude(prompt)


def get_ai_capital_advice(capital: float, allocation: dict) -> str:
    """AI gives capital allocation advice"""
    usd_rate    = get_usd_rate()
    alloc_str   = allocation.get("product_allocation", pd.DataFrame()).to_string()
    cat_str     = allocation.get("category_summary", pd.DataFrame()).to_string()

    prompt = f"""You are Permaweld's Capital Allocation AI.

Available Capital: Rs {capital:,.0f}
USD/INR Rate: {usd_rate:.2f}
Budget in USD: ${capital/usd_rate:,.0f}

ALLOCATION ANALYSIS:
{alloc_str}

CATEGORY SUMMARY:
{cat_str}

Please advise:
1. Is this allocation optimal? Why/Why not?
2. Which category deserves most investment?
3. Which products give best ROI?
4. Risk factors to consider
5. Final recommendation: "Invest Rs X in Y products"

Be specific. Respond in Hinglish."""

    return ask_claude(prompt)


if __name__ == "__main__":
    print("=== Import Planning & Capital Allocation ===\n")

    print("--- Sales Velocity ---")
    velocity = get_sales_velocity()
    if not velocity.empty:
        print(velocity[["product_name","category","closing_bal","velocity_score"]].head(10).to_string())

    print("\n--- Import Plan (Budget: Rs 20L) ---")
    plan = generate_import_plan(2000000)
    if not plan.empty:
        print(plan.head(10).to_string())

    print("\n--- Capital Allocation ---")
    allocation = allocate_capital(2000000)
    if "product_allocation" in allocation:
        print(allocation["product_allocation"].head(10).to_string())

    print("\n--- FX Impact ---")
    fx = get_fx_impact_analysis()
    if not fx.empty:
        print(fx.head(5).to_string())

    print("\n--- AI Import Advice ---")
    if not plan.empty:
        print(get_ai_import_advice(2000000, plan))