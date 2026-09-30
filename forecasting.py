"""
Permaweld Phase 10 — Advanced AI Forecasting
Sales prediction, demand forecasting, risk analysis
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import os
import sqlite3
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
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


# ════════════════════════════════════════════════════════════
# SALES FORECASTING
# ════════════════════════════════════════════════════════════
def forecast_next_month_revenue() -> dict:
    """Predict next month revenue using moving average"""
    monthly = query_db("""
        SELECT substr(date,1,7) as month,
               SUM(amount) as revenue,
               COUNT(*) as orders
        FROM sales
        WHERE date IS NOT NULL
        GROUP BY month
        ORDER BY month
    """)

    if monthly.empty or len(monthly) < 3:
        return {"forecast": 0, "confidence": "Low", "trend": "Unknown"}

    revenues = monthly["revenue"].values.astype(float)

    # Simple moving average (last 3 months)
    if len(revenues) >= 3:
        ma3 = revenues[-3:].mean()
    else:
        ma3 = revenues.mean()

    # Growth rate
    if len(revenues) >= 2:
        growth = (revenues[-1] - revenues[-2]) / (revenues[-2] + 1)
    else:
        growth = 0

    # Forecast
    forecast = ma3 * (1 + growth * 0.5)  # Conservative growth

    # Trend
    if growth > 0.1:   trend = "📈 Growing"
    elif growth < -0.1: trend = "📉 Declining"
    else:               trend = "➡️ Stable"

    # Confidence
    if len(revenues) >= 6: confidence = "High"
    elif len(revenues) >= 3: confidence = "Medium"
    else: confidence = "Low"

    return {
        "forecast":        round(forecast, 0),
        "current_month":   round(float(revenues[-1]), 0),
        "avg_3months":     round(float(ma3), 0),
        "growth_rate":     round(float(growth * 100), 1),
        "trend":           trend,
        "confidence":      confidence,
        "monthly_data":    monthly,
    }


# ════════════════════════════════════════════════════════════
# DEMAND PREDICTION
# ════════════════════════════════════════════════════════════
def predict_stock_demand() -> pd.DataFrame:
    """Predict which products need restocking"""
    stock = query_db("""
        SELECT product_name, category, closing_bal, rate, value
        FROM stock WHERE closing_bal > 0
        ORDER BY value DESC
    """)

    if stock.empty:
        return pd.DataFrame()

    # Simple demand prediction based on stock levels
    stock["monthly_demand_est"] = (stock["value"] * 0.15 / (stock["rate"] + 1)).round(1)
    stock["days_remaining"]     = (stock["closing_bal"] / (stock["monthly_demand_est"] / 30 + 0.001)).round(0)
    stock["days_remaining"]     = stock["days_remaining"].clip(0, 365)
    stock["restock_by"]         = stock["days_remaining"].apply(
        lambda d: (datetime.now() + timedelta(days=int(d))).strftime("%d-%b-%Y")
    )
    stock["urgency"] = stock["days_remaining"].apply(
        lambda d: "🚨 URGENT" if d <= 7 else "⚠️ SOON" if d <= 30 else "✅ OK"
    )

    return stock[["product_name","category","closing_bal",
                   "days_remaining","restock_by","urgency"]].sort_values("days_remaining")


# ════════════════════════════════════════════════════════════
# RISK ANALYSIS
# ════════════════════════════════════════════════════════════
def analyze_business_risks() -> list:
    """Identify key business risks"""
    risks = []
    usd   = get_usd_rate()

    # Risk 1: FX Risk
    if usd > 95:
        risks.append({
            "category": "💱 FX Risk",
            "level":    "HIGH",
            "risk":     f"USD/INR at ₹{usd:.2f} — Import costs 11%+ higher than last year",
            "impact":   f"Every $10,000 order costs ₹{(usd-84.78)*10000:,.0f} extra",
            "mitigation": "Lock in orders now, review selling prices"
        })

    # Risk 2: Outstanding
    try:
        out = query_db("""
            SELECT SUM(pending_amt) as total,
                   SUM(CASE WHEN overdue_days > 90 THEN pending_amt ELSE 0 END) as old
            FROM outstanding
        """)
        if not out.empty:
            total = float(out["total"].iloc[0] or 0)
            old   = float(out["old"].iloc[0] or 0)
            if total > 1000000:
                risks.append({
                    "category": "💳 Collection Risk",
                    "level":    "HIGH",
                    "risk":     f"Rs {total/100000:.1f}L outstanding — Rs {old/100000:.1f}L over 90 days",
                    "impact":   "Cash flow pressure, working capital blocked",
                    "mitigation": "Prioritize collection from top 5 overdue clients"
                })
    except: pass

    # Risk 3: Stock concentration
    try:
        stock = query_db("""
            SELECT category, SUM(value) as val FROM stock
            GROUP BY category ORDER BY val DESC
        """)
        if not stock.empty:
            total_val = stock["val"].sum()
            top_cat   = stock.iloc[0]
            pct       = (top_cat["val"] / total_val * 100) if total_val > 0 else 0
            if pct > 60:
                risks.append({
                    "category": "📦 Stock Concentration",
                    "level":    "MEDIUM",
                    "risk":     f"{top_cat['category']} = {pct:.0f}% of total stock value",
                    "impact":   "Over-reliance on one product category",
                    "mitigation": "Diversify inventory across categories"
                })
    except: pass

    # Risk 4: Customer concentration
    try:
        sales = query_db("""
            SELECT customer_name, SUM(amount) as rev FROM sales
            GROUP BY customer_name ORDER BY rev DESC LIMIT 1
        """)
        total = query_db("SELECT SUM(amount) as t FROM sales")
        if not sales.empty and not total.empty:
            top_rev   = float(sales["rev"].iloc[0] or 0)
            total_rev = float(total["t"].iloc[0] or 1)
            pct       = top_rev / total_rev * 100
            if pct > 30:
                risks.append({
                    "category": "🏢 Customer Concentration",
                    "level":    "MEDIUM",
                    "risk":     f"{sales['customer_name'].iloc[0]} = {pct:.0f}% of revenue",
                    "impact":   "High dependency on single customer",
                    "mitigation": "Diversify customer base, add new clients"
                })
    except: pass

    return risks


# ════════════════════════════════════════════════════════════
# AI FORECASTING ADVISOR
# ════════════════════════════════════════════════════════════
def get_ai_forecast(forecast: dict, risks: list, demand: pd.DataFrame) -> str:
    """AI generates comprehensive forecast and recommendations"""
    usd_rate = get_usd_rate()

    forecast_str = f"""
Revenue Forecast:
- Current Month: Rs {forecast.get('current_month',0):,.0f}
- Next Month Predicted: Rs {forecast.get('forecast',0):,.0f}
- Growth Rate: {forecast.get('growth_rate',0)}%
- Trend: {forecast.get('trend','')}
- Confidence: {forecast.get('confidence','')}
"""
    risks_str = "\n".join([f"[{r['level']}] {r['category']}: {r['risk']}" for r in risks])

    demand_str = demand.head(10).to_string() if not demand.empty else "No data"

    prompt = f"""You are Permaweld's AI Strategic Advisor.

TODAY: {datetime.now().strftime('%d-%b-%Y')}
USD/INR: ₹{usd_rate:.2f}

REVENUE FORECAST:
{forecast_str}

KEY RISKS:
{risks_str}

STOCK DEMAND PREDICTION:
{demand_str}

Please provide a comprehensive strategic forecast:

1. REVENUE OUTLOOK
   - Next month prediction with reasoning
   - Confidence level
   - Key factors affecting revenue

2. CRITICAL RISKS
   - Top 3 risks ranked by severity
   - Immediate action needed

3. STOCK INTELLIGENCE
   - Products to restock urgently
   - Dead stock to liquidate

4. STRATEGIC RECOMMENDATIONS
   - 3 actions for next 30 days
   - 2 actions for next 90 days

5. BOTTOM LINE
   - One paragraph business health summary

Be specific with numbers. Respond in Hinglish."""

    return ask_claude(prompt)


if __name__ == "__main__":
    print("=== Phase 10: Advanced AI Forecasting ===\n")

    print("--- Revenue Forecast ---")
    forecast = forecast_next_month_revenue()
    print(f"Next Month: Rs {forecast['forecast']:,.0f}")
    print(f"Trend: {forecast['trend']}")
    print(f"Confidence: {forecast['confidence']}")

    print("\n--- Business Risks ---")
    risks = analyze_business_risks()
    for r in risks:
        print(f"[{r['level']}] {r['category']}: {r['risk']}")

    print("\n--- Stock Demand ---")
    demand = predict_stock_demand()
    if not demand.empty:
        print(demand.head(10).to_string())

    print("\n--- AI Forecast ---")
    print(get_ai_forecast(forecast, risks, demand))