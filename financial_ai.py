"""
Permaweld Phase 3 — AI Financial Query Assistant
Answers English/Hindi business questions from clean database
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import os
import sqlite3
import pandas as pd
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


# ════════════════════════════════════════════════════════════
# CONTEXT BUILDERS
# ════════════════════════════════════════════════════════════
def build_full_context() -> str:
    """Build complete business context from database"""
    ctx = []

    # Sales summary
    try:
        sales = query_db("SELECT COUNT(*) as txns, SUM(amount) as rev FROM sales")
        if not sales.empty:
            ctx.append(f"SALES: {sales['txns'].iloc[0]} transactions, Revenue: Rs {sales['rev'].iloc[0]:,.0f}")

        top_customers = query_db("""
            SELECT customer_name, COUNT(*) as orders, SUM(amount) as revenue
            FROM sales GROUP BY customer_name
            ORDER BY revenue DESC LIMIT 10
        """)
        if not top_customers.empty:
            ctx.append(f"\nTOP 10 CUSTOMERS BY REVENUE:\n{top_customers.to_string(index=False)}")

        monthly = query_db("""
            SELECT substr(date,1,7) as month, SUM(amount) as revenue
            FROM sales WHERE date IS NOT NULL
            GROUP BY month ORDER BY month DESC LIMIT 12
        """)
        if not monthly.empty:
            ctx.append(f"\nMONTHLY REVENUE TREND:\n{monthly.to_string(index=False)}")
    except: pass

    # Stock summary
    try:
        stock = query_db("SELECT COUNT(*) as products, SUM(value) as total_value FROM stock")
        if not stock.empty:
            ctx.append(f"\nSTOCK: {stock['products'].iloc[0]} products, Value: Rs {stock['total_value'].iloc[0]:,.0f}")

        oos = query_db("SELECT product_name, category FROM stock WHERE closing_bal <= 0")
        if not oos.empty:
            ctx.append(f"\nOUT OF STOCK ({len(oos)} products):\n{oos.to_string(index=False)}")

        low = query_db("SELECT product_name, category, closing_bal FROM stock WHERE closing_bal > 0 AND closing_bal <= 5")
        if not low.empty:
            ctx.append(f"\nLOW STOCK:\n{low.to_string(index=False)}")

        top_stock = query_db("""
            SELECT product_name, category, closing_bal, rate, value
            FROM stock ORDER BY value DESC LIMIT 15
        """)
        if not top_stock.empty:
            ctx.append(f"\nTOP PRODUCTS BY STOCK VALUE:\n{top_stock.to_string(index=False)}")
    except: pass

    # Outstanding
    try:
        out = query_db("SELECT COUNT(*) as bills, SUM(pending_amt) as total FROM outstanding")
        if not out.empty:
            ctx.append(f"\nOUTSTANDING: {out['bills'].iloc[0]} bills, Total: Rs {out['total'].iloc[0]:,.0f}")

        critical = query_db("""
            SELECT customer_name, SUM(pending_amt) as amount, MAX(overdue_days) as max_days
            FROM outstanding GROUP BY customer_name
            ORDER BY amount DESC LIMIT 10
        """)
        if not critical.empty:
            ctx.append(f"\nTOP OUTSTANDING CLIENTS:\n{critical.to_string(index=False)}")
    except: pass

    # FX Rate
    try:
        fx = query_db("SELECT rate_inr FROM fx_rates ORDER BY id DESC LIMIT 1")
        if not fx.empty:
            ctx.append(f"\nUSD/INR RATE: ₹{fx['rate_inr'].iloc[0]:.2f}")
    except: pass

    return "\n".join(ctx)


def build_targeted_context(query: str) -> str:
    """Build targeted context based on query type"""
    q = query.lower()
    ctx_parts = []

    # Sales related
    if any(w in q for w in ["sales","revenue","customer","client","order","top"]):
        top = query_db("""
            SELECT customer_name, COUNT(*) as orders, SUM(amount) as revenue
            FROM sales GROUP BY customer_name ORDER BY revenue DESC LIMIT 15
        """)
        if not top.empty:
            ctx_parts.append(f"TOP CUSTOMERS:\n{top.to_string(index=False)}")

        monthly = query_db("""
            SELECT substr(date,1,7) as month, SUM(amount) as revenue,
                   COUNT(*) as transactions
            FROM sales WHERE date IS NOT NULL
            GROUP BY month ORDER BY month
        """)
        if not monthly.empty:
            ctx_parts.append(f"\nMONTHLY SALES:\n{monthly.to_string(index=False)}")

    # Stock related
    if any(w in q for w in ["stock","inventory","product","slow","fast","moving","reorder","order"]):
        stock = query_db("""
            SELECT product_name, category, closing_bal, rate, value
            FROM stock ORDER BY value DESC
        """)
        if not stock.empty:
            ctx_parts.append(f"STOCK DATA:\n{stock.to_string(index=False)}")

    # Outstanding related
    if any(w in q for w in ["outstanding","payment","pending","overdue","receivable","collect"]):
        out = query_db("""
            SELECT customer_name, SUM(pending_amt) as pending,
                   MAX(overdue_days) as overdue_days, COUNT(*) as bills
            FROM outstanding GROUP BY customer_name
            ORDER BY pending DESC
        """)
        if not out.empty:
            ctx_parts.append(f"OUTSTANDING:\n{out.to_string(index=False)}")

    # Dollar/FX related
    if any(w in q for w in ["dollar","usd","fx","forex","import","currency","rate"]):
        fx = query_db("SELECT rate_inr, date FROM fx_rates ORDER BY id DESC LIMIT 5")
        if not fx.empty:
            ctx_parts.append(f"FX RATES:\n{fx.to_string(index=False)}")

    # If nothing specific — use full context
    if not ctx_parts:
        return build_full_context()

    return "\n".join(ctx_parts)


# ════════════════════════════════════════════════════════════
# AI QUERY ENGINE
# ════════════════════════════════════════════════════════════
SYSTEM_PROMPT = """You are Permaweld's AI Financial Intelligence Assistant.

You have access to real business data from Tally:
- Sales transactions
- Stock/inventory
- Outstanding payments
- USD/INR exchange rates

Your job:
1. Answer business questions accurately using the data
2. Give specific numbers — never vague answers
3. Highlight critical issues (overdue payments, low stock)
4. Suggest actionable next steps
5. Be concise but complete

Language: Respond in English (Hindi + English mix) unless asked otherwise.

IMPORTANT RULES:
- Always cite specific numbers from data
- Flag urgent issues clearly
- Suggest 1-2 concrete actions
- Keep response under 300 words"""


def ask_financial_ai(query: str, chat_history: list = None) -> str:
    """Main AI query function"""
    import anthropic

    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    # Build targeted context
    context = build_targeted_context(query)

    # Build messages
    messages = []

    # Add chat history (last 6 messages)
    if chat_history:
        for msg in chat_history[-6:]:
            messages.append({
                "role":    msg["role"],
                "content": msg["content"]
            })

    # Add current query with context
    full_query = f"""REAL BUSINESS DATA:
{context}

Today: {datetime.now().strftime('%d-%b-%Y %A')}
USD/INR: Check FX rates above

QUESTION: {query}

Answer using the actual data above. Be specific with numbers."""

    messages.append({"role": "user", "content": full_query})

    try:
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1000,
            system=SYSTEM_PROMPT,
            messages=messages
        )
        return response.content[0].text
    except Exception as e:
        return f"Error: {e}"


# ════════════════════════════════════════════════════════════
# PREDEFINED BUSINESS QUERIES
# ════════════════════════════════════════════════════════════
QUICK_QUERIES = [
    # Sales
    "Which customers generated highest revenue?",
    "What is the monthly sales trend?",
    "Which month had highest sales?",
    "How many unique customers do we have?",

    # Stock
    "Which products are out of stock?",
    "What are the slow moving products?",
    "Which products should be reordered?",
    "What is total stock value?",

    # Outstanding
    "Which customers have highest outstanding?",
    "How much total payment is pending?",
    "Which customers are most overdue?",
    "What is the ageing analysis?",

    # Business Intelligence
    "What are today's top priorities?",
    "Give me complete business health report",
    "What actions should I take today?",
    "If USD goes to 100, what happens to our costs?",
]


# ════════════════════════════════════════════════════════════
# TEST
# ════════════════════════════════════════════════════════════
if __name__ == "__main__":
    print("=== AI Financial Query Assistant ===\n")

    test_queries = [
        "Which customers generated highest revenue?",
        "Which products are out of stock?",
        "How much total payment is pending?",
        "What are today's top priorities?",
    ]

    for q in test_queries:
        print(f"\n❓ {q}")
        print("-" * 40)
        answer = ask_financial_ai(q)
        print(answer)
        print()