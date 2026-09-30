"""
Permaweld Phase 4 — Recent Quarter Validation
Tests AI accuracy with latest quarter data
Validates: sales trends, customer movement, stock, profitability
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import os
import sqlite3
import pandas as pd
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


# ════════════════════════════════════════════════════════════
# QUARTER DETECTION
# ════════════════════════════════════════════════════════════
def get_current_quarter() -> dict:
    """Get current financial quarter (Indian FY: Apr-Mar)"""
    today = datetime.now()
    month = today.month

    if month in [4, 5, 6]:
        q, start, end = "Q1", f"{today.year}-04-01", f"{today.year}-06-30"
    elif month in [7, 8, 9]:
        q, start, end = "Q2", f"{today.year}-07-01", f"{today.year}-09-30"
    elif month in [10, 11, 12]:
        q, start, end = "Q3", f"{today.year}-10-01", f"{today.year}-12-31"
    else:
        q, start, end = "Q4", f"{today.year}-01-01", f"{today.year}-03-31"

    return {"quarter": q, "start": start, "end": end, "year": today.year}


def get_quarter_dates(quarter: str, year: int) -> tuple:
    """Get start and end dates for a quarter"""
    quarters = {
        "Q1": (f"{year}-04-01", f"{year}-06-30"),
        "Q2": (f"{year}-07-01", f"{year}-09-30"),
        "Q3": (f"{year}-10-01", f"{year}-12-31"),
        "Q4": (f"{year}-01-01", f"{year}-03-31"),
    }
    return quarters.get(quarter, (f"{year}-01-01", f"{year}-12-31"))


# ════════════════════════════════════════════════════════════
# QUARTER ANALYSIS
# ════════════════════════════════════════════════════════════
def get_quarterly_sales() -> pd.DataFrame:
    """Get sales by quarter"""
    return query_db("""
        SELECT
            CASE
                WHEN CAST(substr(date,6,2) AS INT) BETWEEN 4 AND 6  THEN 'Q1'
                WHEN CAST(substr(date,6,2) AS INT) BETWEEN 7 AND 9  THEN 'Q2'
                WHEN CAST(substr(date,6,2) AS INT) BETWEEN 10 AND 12 THEN 'Q3'
                ELSE 'Q4'
            END as quarter,
            substr(date,1,4) as year,
            COUNT(*) as transactions,
            SUM(amount) as revenue,
            COUNT(DISTINCT customer_name) as customers
        FROM sales
        WHERE date IS NOT NULL
        GROUP BY quarter, year
        ORDER BY year, quarter
    """)


def get_top_customers_this_quarter() -> pd.DataFrame:
    """Top customers in current quarter"""
    q = get_current_quarter()
    return query_db("""
        SELECT customer_name,
               COUNT(*) as orders,
               SUM(amount) as revenue
        FROM sales
        WHERE date >= ? AND date <= ?
        GROUP BY customer_name
        ORDER BY revenue DESC
        LIMIT 10
    """, (q["start"], q["end"]))


def get_customer_movement() -> pd.DataFrame:
    """Customers who were active last quarter but not this quarter"""
    q = get_current_quarter()

    # Previous quarter
    today = datetime.now()
    prev_end   = datetime.strptime(q["start"], "%Y-%m-%d") - timedelta(days=1)
    prev_start = prev_end.replace(day=1) - timedelta(days=60)

    current_customers = query_db("""
        SELECT DISTINCT customer_name FROM sales
        WHERE date >= ? AND date <= ?
    """, (q["start"], q["end"]))

    previous_customers = query_db("""
        SELECT DISTINCT customer_name FROM sales
        WHERE date >= ? AND date <= ?
    """, (prev_start.strftime("%Y-%m-%d"), prev_end.strftime("%Y-%m-%d")))

    if current_customers.empty or previous_customers.empty:
        return pd.DataFrame()

    curr_set = set(current_customers["customer_name"])
    prev_set = set(previous_customers["customer_name"])

    lost     = prev_set - curr_set
    new      = curr_set - prev_set
    retained = curr_set & prev_set

    return pd.DataFrame({
        "Category": ["New Customers", "Lost Customers", "Retained"],
        "Count":    [len(new), len(lost), len(retained)],
        "Names":    [", ".join(list(new)[:5]),
                     ", ".join(list(lost)[:5]),
                     f"{len(retained)} customers"]
    })


def get_stock_aging() -> pd.DataFrame:
    """Stock aging analysis — what's moving vs dead"""
    # Compare stock with sales
    stock = query_db("""
        SELECT s.product_name, s.category, s.closing_bal, s.rate, s.value
        FROM stock s
        ORDER BY s.value DESC
    """)

    if stock.empty:
        return pd.DataFrame()

    # Check which products had recent sales
    sales_products = query_db("""
        SELECT DISTINCT lower(customer_name) as name FROM sales
        WHERE date >= date('now', '-90 days')
    """)

    stock["status"] = "Unknown"
    stock["days_without_sale"] = 90  # default

    return stock


def get_quarter_validation_report() -> dict:
    """Complete quarter validation report"""
    q           = get_current_quarter()
    qtr_sales   = get_quarterly_sales()
    top_cust    = get_top_customers_this_quarter()
    movement    = get_customer_movement()

    # Current quarter stats
    # Bug found and fixed this session (Batch 5 / next-app migration):
    # this used to filter by quarter LABEL only ("Q2"), ignoring the year
    # column entirely. Since data/permaweld.db's `sales` table only
    # contains FY2022-23 rows, this silently matched 2022's "Q2" row and
    # presented it as the 2026 "current quarter" — same-shaped numbers,
    # wrong year, no error. Now requires both quarter and year to match,
    # so an actually-absent current quarter correctly returns 0/empty
    # instead of a stale, mislabeled figure.
    curr_q_data = (
        qtr_sales[(qtr_sales["quarter"] == q["quarter"]) & (qtr_sales["year"].astype(str) == str(q["year"]))]
        if not qtr_sales.empty
        else pd.DataFrame()
    )

    report = {
        "quarter":          q["quarter"],
        "period":           f"{q['start']} to {q['end']}",
        "quarterly_data":   qtr_sales,
        "top_customers":    top_cust,
        "customer_movement":movement,
        "current_revenue":  float(curr_q_data["revenue"].sum()) if not curr_q_data.empty else 0,
        "current_orders":   int(curr_q_data["transactions"].sum()) if not curr_q_data.empty else 0,
    }

    return report


# ════════════════════════════════════════════════════════════
# AI VALIDATION
# ════════════════════════════════════════════════════════════
def validate_with_ai(report: dict) -> str:
    """AI validates the quarter data and gives insights"""
    qtr_str = report["quarterly_data"].to_string() if not report["quarterly_data"].empty else "No data"
    top_str = report["top_customers"].to_string()  if not report["top_customers"].empty else "No data"
    mov_str = report["customer_movement"].to_string() if not report["customer_movement"].empty else "No data"

    prompt = f"""You are Permaweld's Financial Intelligence System.

QUARTERLY ANALYSIS REPORT:
Period: {report['period']}
Current Quarter: {report['quarter']}
Revenue: Rs {report['current_revenue']:,.0f}
Orders: {report['current_orders']}

QUARTERLY SALES TREND:
{qtr_str}

TOP CUSTOMERS THIS QUARTER:
{top_str}

CUSTOMER MOVEMENT:
{mov_str}

Please provide:
1. Quarter performance summary
2. Trend analysis (improving/declining?)
3. Customer movement insights (new/lost)
4. Top 3 concerns
5. Top 3 opportunities
6. Recommended actions

Be specific with numbers. Respond in Hinglish."""

    return ask_claude(prompt)


# ════════════════════════════════════════════════════════════
# STREAMLIT PAGE FUNCTION
# ════════════════════════════════════════════════════════════
def show_quarter_validation():
    """Streamlit page for quarter validation"""
    import streamlit as st

    st.markdown('<div style="background:linear-gradient(135deg,#1B5E20,#2E7D32);padding:1.5rem;border-radius:12px;color:white;margin-bottom:1rem;">'
                '<h2>📊 Quarter Validation</h2>'
                '<p>Validate AI accuracy with latest quarter data</p></div>',
                unsafe_allow_html=True)

    # Quarter selector
    q = get_current_quarter()
    c1,c2 = st.columns(2)
    sel_q    = c1.selectbox("Quarter:", ["Q1","Q2","Q3","Q4"], index=["Q1","Q2","Q3","Q4"].index(q["quarter"]))
    sel_year = c2.number_input("Year:", value=datetime.now().year, min_value=2020, max_value=2030)

    if st.button("📊 Generate Quarter Report", type="primary", use_container_width=True):
        with st.spinner("Analyzing quarter data..."):
            report = get_quarter_validation_report()

        # KPIs
        c1,c2,c3 = st.columns(3)
        c1.metric("💰 Quarter Revenue", f"Rs {report['current_revenue']:,.0f}")
        c2.metric("📋 Orders",          report['current_orders'])
        c3.metric("📅 Period",          report['period'])
        st.markdown("<br>", unsafe_allow_html=True)

        # Quarterly trend
        if not report["quarterly_data"].empty:
            st.markdown("**📈 Quarterly Revenue Trend:**")
            st.dataframe(report["quarterly_data"], use_container_width=True, hide_index=True)

        # Top customers
        if not report["top_customers"].empty:
            st.markdown(f"**🏆 Top Customers — {sel_q}:**")
            st.dataframe(report["top_customers"], use_container_width=True, hide_index=True)

        # Customer movement
        if not report["customer_movement"].empty:
            st.markdown("**👥 Customer Movement:**")
            st.dataframe(report["customer_movement"], use_container_width=True, hide_index=True)

        # AI Analysis
        st.markdown("---")
        st.markdown("**🤖 AI Quarter Analysis:**")
        with st.spinner("AI analyzing..."):
            ai_analysis = validate_with_ai(report)
        st.markdown(f"""
        <div style="background:rgba(46,125,50,0.1);border:1px solid rgba(46,125,50,0.3);
        border-radius:12px;padding:1.5rem;line-height:1.8;">
        {ai_analysis.replace(chr(10),'<br>')}
        </div>""", unsafe_allow_html=True)


if __name__ == "__main__":
    print("=== Phase 4: Quarter Validation ===\n")
    report = get_quarter_validation_report()
    print(f"Quarter: {report['quarter']}")
    print(f"Period:  {report['period']}")
    print(f"Revenue: Rs {report['current_revenue']:,.0f}")
    print(f"\nQuarterly Data:\n{report['quarterly_data'].to_string()}")
    print(f"\nTop Customers:\n{report['top_customers'].to_string()}")
    print(f"\nAI Analysis:")
    print(validate_with_ai(report))