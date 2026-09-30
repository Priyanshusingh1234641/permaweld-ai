"""
Permaweld Phase 2 — Clean Business Database
Converts Tally exported data into structured SQLite database
Tables: products, customers, suppliers, sales, stock, outstanding, fx_rates
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import os
import sqlite3
import pandas as pd
from datetime import datetime

DB_PATH    = r"C:\Users\rajpu\Desktop\permaweld_ai\data\permaweld.db"
TALLY_DIR  = r"C:\Users\rajpu\Desktop\permaweld_ai\data\tally_exports"

os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)


# ════════════════════════════════════════════════════════════
# DATABASE SETUP
# ════════════════════════════════════════════════════════════
def get_connection():
    return sqlite3.connect(DB_PATH)


def create_tables():
    """Create all database tables"""
    conn = get_connection()
    c    = conn.cursor()

    # Product Master
    c.execute("""
    CREATE TABLE IF NOT EXISTS products (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        product_name  TEXT NOT NULL,
        category      TEXT,
        unit          TEXT,
        current_stock REAL DEFAULT 0,
        rate          REAL DEFAULT 0,
        stock_value   REAL DEFAULT 0,
        last_updated  TEXT,
        UNIQUE(product_name)
    )""")

    # Customer Master
    c.execute("""
    CREATE TABLE IF NOT EXISTS customers (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_name TEXT NOT NULL,
        total_revenue REAL DEFAULT 0,
        total_orders  INTEGER DEFAULT 0,
        last_order    TEXT,
        outstanding   REAL DEFAULT 0,
        overdue_days  REAL DEFAULT 0,
        UNIQUE(customer_name)
    )""")

    # Sales Table
    c.execute("""
    CREATE TABLE IF NOT EXISTS sales (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        date          TEXT,
        customer_name TEXT,
        voucher_no    TEXT,
        vch_type      TEXT,
        amount        REAL DEFAULT 0,
        source        TEXT DEFAULT 'tally',
        created_at    TEXT DEFAULT CURRENT_TIMESTAMP
    )""")

    # Stock Table
    c.execute("""
    CREATE TABLE IF NOT EXISTS stock (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        product_name  TEXT,
        category      TEXT,
        quantity      REAL DEFAULT 0,
        rate          REAL DEFAULT 0,
        value         REAL DEFAULT 0,
        closing_bal   REAL DEFAULT 0,
        last_updated  TEXT,
        UNIQUE(product_name)
    )""")

    # Outstanding Table
    c.execute("""
    CREATE TABLE IF NOT EXISTS outstanding (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_name TEXT,
        ref_no        TEXT,
        bill_date     TEXT,
        due_date      TEXT,
        pending_amt   REAL DEFAULT 0,
        overdue_days  REAL DEFAULT 0,
        last_updated  TEXT
    )""")

    # FX Rates Table
    c.execute("""
    CREATE TABLE IF NOT EXISTS fx_rates (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        date       TEXT,
        currency   TEXT DEFAULT 'USD',
        rate_inr   REAL,
        source     TEXT DEFAULT 'auto',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""")

    # Sync Log
    c.execute("""
    CREATE TABLE IF NOT EXISTS sync_log (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        table_name TEXT,
        records    INTEGER,
        status     TEXT,
        synced_at  TEXT DEFAULT CURRENT_TIMESTAMP
    )""")

    conn.commit()
    conn.close()
    print("✅ All tables created!")


# ════════════════════════════════════════════════════════════
# DATA LOADERS
# ════════════════════════════════════════════════════════════
def load_sales_to_db():
    """Load Tally sales into database"""
    from utils.tally_loader import load_tally_sales
    df = load_tally_sales()
    if df.empty:
        print("❌ No sales data")
        return 0

    conn = get_connection()
    try:
        # Clear old data
        conn.execute("DELETE FROM sales WHERE source='tally'")

        records = []
        for _, row in df.iterrows():
            records.append((
                str(row.get("date",""))[:10] if pd.notna(row.get("date")) else None,
                str(row.get("client_name","")).strip()[:200],
                str(row.get("voucher_no","")).strip()[:50],
                str(row.get("vch_type","")).strip()[:50],
                float(row.get("gross_total", 0)),
                "tally"
            ))

        conn.executemany("""
            INSERT INTO sales (date, customer_name, voucher_no, vch_type, amount, source)
            VALUES (?,?,?,?,?,?)
        """, records)

        conn.commit()
        print(f"✅ Sales: {len(records)} records loaded")

        # Log
        conn.execute("INSERT INTO sync_log (table_name, records, status) VALUES (?,?,?)",
                     ("sales", len(records), "success"))
        conn.commit()
        return len(records)

    except Exception as e:
        print(f"❌ Sales DB error: {e}")
        return 0
    finally:
        conn.close()


def load_stock_to_db():
    """Load Tally stock into database"""
    from utils.tally_loader import load_tally_stock
    df = load_tally_stock()
    if df.empty:
        print("❌ No stock data")
        return 0

    conn = get_connection()
    try:
        conn.execute("DELETE FROM stock")
        conn.execute("DELETE FROM products")

        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        records_stock    = []
        records_products = []

        for _, row in df.iterrows():
            prod = str(row.get("product","")).strip()[:200]
            cat  = str(row.get("category","")).strip()[:100]
            qty  = float(row.get("quantity",  0))
            rate = float(row.get("rate",      0))
            val  = float(row.get("value",     0))
            bal  = float(row.get("closing_balance", qty))

            records_stock.append((prod, cat, qty, rate, val, bal, now))
            records_products.append((prod, cat, bal, rate, val, now))

        conn.executemany("""
            INSERT OR REPLACE INTO stock
            (product_name, category, quantity, rate, value, closing_bal, last_updated)
            VALUES (?,?,?,?,?,?,?)
        """, records_stock)

        conn.executemany("""
            INSERT OR REPLACE INTO products
            (product_name, category, current_stock, rate, stock_value, last_updated)
            VALUES (?,?,?,?,?,?)
        """, records_products)

        conn.commit()
        print(f"✅ Stock: {len(records_stock)} products loaded")

        conn.execute("INSERT INTO sync_log (table_name, records, status) VALUES (?,?,?)",
                     ("stock", len(records_stock), "success"))
        conn.commit()
        return len(records_stock)

    except Exception as e:
        print(f"❌ Stock DB error: {e}")
        return 0
    finally:
        conn.close()


def load_outstanding_to_db():
    """Load Tally outstanding into database"""
    from utils.tally_loader import load_tally_outstanding
    df = load_tally_outstanding()
    if df.empty:
        print("❌ No outstanding data")
        return 0

    conn = get_connection()
    try:
        conn.execute("DELETE FROM outstanding")

        now     = datetime.now().strftime("%Y-%m-%d %H:%M")
        records = []

        for _, row in df.iterrows():
            records.append((
                str(row.get("client_name","")).strip()[:200],
                str(row.get("ref_no","")).strip()[:50],
                str(row.get("bill_date",""))[:10] if pd.notna(row.get("bill_date")) else None,
                str(row.get("due_date",""))[:10]  if pd.notna(row.get("due_date"))  else None,
                float(row.get("pending_amount", 0)),
                float(row.get("overdue_days",   0)),
                now
            ))

        conn.executemany("""
            INSERT INTO outstanding
            (customer_name, ref_no, bill_date, due_date, pending_amt, overdue_days, last_updated)
            VALUES (?,?,?,?,?,?,?)
        """, records)

        # Update customer master
        conn.execute("DELETE FROM customers")
        conn.execute("""
            INSERT OR REPLACE INTO customers (customer_name, outstanding, overdue_days)
            SELECT customer_name,
                   SUM(pending_amt),
                   MAX(overdue_days)
            FROM outstanding
            GROUP BY customer_name
        """)

        conn.commit()
        print(f"✅ Outstanding: {len(records)} bills loaded")

        conn.execute("INSERT INTO sync_log (table_name, records, status) VALUES (?,?,?)",
                     ("outstanding", len(records), "success"))
        conn.commit()
        return len(records)

    except Exception as e:
        print(f"❌ Outstanding DB error: {e}")
        return 0
    finally:
        conn.close()


def load_fx_rate():
    """Load current USD/INR rate"""
    try:
        import requests
        r    = requests.get("https://api.exchangerate-api.com/v4/latest/USD", timeout=5)
        rate = r.json()["rates"]["INR"]
    except:
        rate = 96.13  # fallback

    conn = get_connection()
    try:
        today = datetime.now().strftime("%Y-%m-%d")
        conn.execute("""
            INSERT INTO fx_rates (date, currency, rate_inr, source)
            VALUES (?,?,?,?)
        """, (today, "USD", rate, "auto"))
        conn.commit()
        print(f"✅ FX Rate: USD/INR = {rate:.2f}")
        return rate
    finally:
        conn.close()


# ════════════════════════════════════════════════════════════
# QUERY FUNCTIONS
# ════════════════════════════════════════════════════════════
def query_db(sql: str, params=()) -> pd.DataFrame:
    """Run SQL query and return DataFrame"""
    conn = get_connection()
    try:
        return pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()


def get_top_products_by_sales(limit=20) -> pd.DataFrame:
    return query_db("""
        SELECT customer_name, COUNT(*) as orders, SUM(amount) as revenue
        FROM sales
        GROUP BY customer_name
        ORDER BY revenue DESC
        LIMIT ?
    """, (limit,))


def get_slow_moving_stock(days=90) -> pd.DataFrame:
    return query_db("""
        SELECT product_name, category, closing_bal, rate, value
        FROM stock
        WHERE closing_bal > 0
        ORDER BY closing_bal DESC
    """)


def get_outstanding_ageing() -> pd.DataFrame:
    return query_db("""
        SELECT
            customer_name,
            SUM(pending_amt) as total_pending,
            MAX(overdue_days) as max_overdue,
            COUNT(*) as bills
        FROM outstanding
        GROUP BY customer_name
        ORDER BY total_pending DESC
    """)


def get_db_summary() -> dict:
    """Get database summary"""
    try:
        sales_count  = query_db("SELECT COUNT(*) as c FROM sales")["c"].iloc[0]
        sales_rev    = query_db("SELECT SUM(amount) as s FROM sales")["s"].iloc[0] or 0
        stock_count  = query_db("SELECT COUNT(*) as c FROM stock")["c"].iloc[0]
        out_count    = query_db("SELECT COUNT(*) as c FROM outstanding")["c"].iloc[0]
        out_amt      = query_db("SELECT SUM(pending_amt) as s FROM outstanding")["s"].iloc[0] or 0
        fx_rate      = query_db("SELECT rate_inr FROM fx_rates ORDER BY id DESC LIMIT 1")
        last_fx      = fx_rate["rate_inr"].iloc[0] if not fx_rate.empty else 96.13
        last_sync    = query_db("SELECT MAX(synced_at) as t FROM sync_log")["t"].iloc[0] or "Never"

        return {
            "sales_records":    int(sales_count),
            "total_revenue":    float(sales_rev),
            "stock_products":   int(stock_count),
            "outstanding_bills":int(out_count),
            "total_outstanding":float(out_amt),
            "usd_inr_rate":     float(last_fx),
            "last_sync":        str(last_sync),
        }
    except Exception as e:
        return {"error": str(e)}


# ════════════════════════════════════════════════════════════
# MASTER SYNC
# ════════════════════════════════════════════════════════════
def run_full_sync():
    """Run complete database sync from Tally files"""
    print(f"\n{'='*50}")
    print(f"🔄 PERMAWELD DATABASE SYNC")
    print(f"Time: {datetime.now().strftime('%d-%b-%Y %H:%M')}")
    print(f"{'='*50}\n")

    # Create tables
    create_tables()

    # Load all data
    s1 = load_sales_to_db()
    s2 = load_stock_to_db()
    s3 = load_outstanding_to_db()
    s4 = load_fx_rate()

    print(f"\n{'='*50}")
    print("✅ SYNC COMPLETE!")
    print(f"Sales:       {s1} records")
    print(f"Stock:       {s2} products")
    print(f"Outstanding: {s3} bills")
    print(f"USD/INR:     ₹{s4:.2f}")

    summary = get_db_summary()
    print(f"\nDB Summary:")
    print(f"  Revenue:     Rs {summary.get('total_revenue',0):,.0f}")
    print(f"  Outstanding: Rs {summary.get('total_outstanding',0):,.0f}")
    print(f"  Products:    {summary.get('stock_products',0)}")
    print(f"{'='*50}")

    return summary


if __name__ == "__main__":
    run_full_sync()

    print("\n--- Top Customers ---")
    print(get_top_products_by_sales(10).to_string())

    print("\n--- Outstanding Ageing ---")
    print(get_outstanding_ageing().head(10).to_string())