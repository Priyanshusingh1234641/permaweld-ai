"""
Permaweld Database Manager — SQLite
Tables: sales, tenders, accounts
"""
import sqlite3
import pandas as pd
import os
from datetime import datetime

DB_PATH = "C:/Users/rajpu/Desktop/permaweld_ai/permaweld.db"


def get_connection():
    return sqlite3.connect(DB_PATH)


def init_database():
    """Create tables if not exist"""
    conn = get_connection()
    c = conn.cursor()

    # Sales table
    c.execute("""
        CREATE TABLE IF NOT EXISTS sales (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            tender_id       TEXT,
            client_name     TEXT NOT NULL,
            order_value     REAL DEFAULT 0,
            status          TEXT DEFAULT 'pending',
            product         TEXT,
            stock_status    TEXT DEFAULT 'in_stock',
            transit_status  TEXT DEFAULT 'pending',
            order_complete  TEXT DEFAULT 'No',
            offer_date      TEXT,
            tender_date     TEXT,
            created_at      TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Tenders table
    c.execute("""
        CREATE TABLE IF NOT EXISTS tenders (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            tender_id           TEXT,
            client_name         TEXT NOT NULL,
            tender_value        REAL DEFAULT 0,
            estimated_cost      REAL DEFAULT 0,
            actual_cost         REAL DEFAULT 0,
            allocated_manpower  INTEGER DEFAULT 0,
            actual_manpower     INTEGER DEFAULT 0,
            po_received         INTEGER DEFAULT 0,
            submitted_on_time   INTEGER DEFAULT 1,
            deadline            TEXT,
            current_year_po     TEXT DEFAULT 'No',
            created_at          TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Accounts table
    c.execute("""
        CREATE TABLE IF NOT EXISTS accounts (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            client_name         TEXT NOT NULL,
            invoice_amount      REAL DEFAULT 0,
            payment_received    REAL DEFAULT 0,
            outstanding_amount  REAL DEFAULT 0,
            payment_status      TEXT DEFAULT 'partial',
            payment_date        TEXT,
            payment_days        INTEGER DEFAULT 0,
            od_limit            REAL DEFAULT 0,
            od_used             REAL DEFAULT 0,
            receipt_no          TEXT,
            contribution        REAL DEFAULT 0,
            created_at          TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()


# ── GET DATA ──────────────────────────────────────────────────
def get_sales() -> pd.DataFrame:
    try:
        conn = get_connection()
        df = pd.read_sql("SELECT * FROM sales ORDER BY id DESC", conn)
        conn.close()
        return df
    except Exception as e:
        print(f"get_sales error: {e}")
        return pd.DataFrame()


def get_tenders() -> pd.DataFrame:
    try:
        conn = get_connection()
        df = pd.read_sql("SELECT * FROM tenders ORDER BY id DESC", conn)
        conn.close()
        # Convert 0/1 to bool for compatibility
        if not df.empty:
            if "po_received"       in df.columns: df["po_received"]       = df["po_received"].astype(bool)
            if "submitted_on_time" in df.columns: df["submitted_on_time"] = df["submitted_on_time"].astype(bool)
        return df
    except Exception as e:
        print(f"get_tenders error: {e}")
        return pd.DataFrame()


def get_accounts() -> pd.DataFrame:
    try:
        conn = get_connection()
        df = pd.read_sql("SELECT * FROM accounts ORDER BY id DESC", conn)
        conn.close()
        # Calculate outstanding automatically
        if not df.empty and "invoice_amount" in df.columns:
            df["outstanding_amount"] = df["invoice_amount"] - df["payment_received"]
            df["payment_status"] = df.apply(
                lambda r: "paid"    if r["outstanding_amount"] <= 0
                     else "overdue" if r["payment_days"] > 45
                     else "partial",
                axis=1
            )
        return df
    except Exception as e:
        print(f"get_accounts error: {e}")
        return pd.DataFrame()


# ── ADD DATA ──────────────────────────────────────────────────
def add_sales_entry(data: dict) -> bool:
    try:
        conn = get_connection()
        conn.execute("""
            INSERT INTO sales
            (tender_id, client_name, order_value, status, product,
             stock_status, transit_status, order_complete, offer_date, tender_date)
            VALUES (?,?,?,?,?,?,?,?,?,?)
        """, (
            data.get("tender_id",""),
            data.get("client_name",""),
            data.get("order_value", 0),
            data.get("status","pending"),
            data.get("product",""),
            data.get("stock_status","in_stock"),
            data.get("transit_status","pending"),
            data.get("order_complete","No"),
            data.get("offer_date", str(datetime.now().date())),
            data.get("tender_date", str(datetime.now().date())),
        ))
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"add_sales error: {e}")
        return False


def add_tender_entry(data: dict) -> bool:
    try:
        conn = get_connection()
        conn.execute("""
            INSERT INTO tenders
            (tender_id, client_name, tender_value, estimated_cost, actual_cost,
             allocated_manpower, actual_manpower, po_received, submitted_on_time,
             deadline, current_year_po)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """, (
            data.get("tender_id",""),
            data.get("client_name",""),
            data.get("tender_value", 0),
            data.get("estimated_cost", 0),
            data.get("actual_cost", 0),
            data.get("allocated_manpower", 0),
            data.get("actual_manpower", 0),
            1 if data.get("po_received") else 0,
            1 if data.get("submitted_on_time", True) else 0,
            data.get("deadline",""),
            data.get("current_year_po","No"),
        ))
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"add_tender error: {e}")
        return False


def add_accounts_entry(data: dict) -> bool:
    try:
        invoice  = data.get("invoice_amount", 0)
        received = data.get("payment_received", 0)
        outstanding = invoice - received
        pay_days = data.get("payment_days", 0)

        if outstanding <= 0:    status = "paid"
        elif pay_days > 45:     status = "overdue"
        else:                   status = "partial"

        conn = get_connection()
        conn.execute("""
            INSERT INTO accounts
            (client_name, invoice_amount, payment_received, outstanding_amount,
             payment_status, payment_date, payment_days, od_limit, od_used,
             receipt_no, contribution)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """, (
            data.get("client_name",""),
            invoice,
            received,
            outstanding,
            status,
            data.get("payment_date",""),
            pay_days,
            data.get("od_limit", 0),
            data.get("od_used", 0),
            data.get("receipt_no",""),
            data.get("contribution", 0),
        ))
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"add_accounts error: {e}")
        return False


# ── UPDATE PAYMENT ────────────────────────────────────────────
def update_payment(record_id: int, new_total_received: float, receipt_no: str = "") -> bool:
    try:
        conn = get_connection()
        row = conn.execute("SELECT invoice_amount, payment_days FROM accounts WHERE id=?", (record_id,)).fetchone()
        if not row:
            conn.close()
            return False

        invoice     = row[0]
        pay_days    = row[1]
        outstanding = invoice - new_total_received

        if outstanding <= 0:    status = "paid"
        elif pay_days > 45:     status = "overdue"
        else:                   status = "partial"

        conn.execute("""
            UPDATE accounts
            SET payment_received=?, outstanding_amount=?, payment_status=?,
                receipt_no=?, payment_date=?
            WHERE id=?
        """, (
            new_total_received,
            outstanding,
            status,
            receipt_no,
            str(datetime.now().date()),
            record_id
        ))
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"update_payment error: {e}")
        return False


# ── DELETE ────────────────────────────────────────────────────
def delete_sales(record_id: int) -> bool:
    try:
        conn = get_connection()
        conn.execute("DELETE FROM sales WHERE id=?", (record_id,))
        conn.commit(); conn.close()
        return True
    except Exception as e:
        print(f"delete_sales error: {e}")
        return False


def delete_tender(record_id: int) -> bool:
    try:
        conn = get_connection()
        conn.execute("DELETE FROM tenders WHERE id=?", (record_id,))
        conn.commit(); conn.close()
        return True
    except Exception as e:
        print(f"delete_tender error: {e}")
        return False


def delete_account(record_id: int) -> bool:
    try:
        conn = get_connection()
        conn.execute("DELETE FROM accounts WHERE id=?", (record_id,))
        conn.commit(); conn.close()
        return True
    except Exception as e:
        print(f"delete_account error: {e}")
        return False


if __name__ == "__main__":
    init_database()
    print("✅ Database initialized!")
    print(f"📁 Location: {DB_PATH}")
    print(f"📊 Sales records:   {len(get_sales())}")
    print(f"📊 Tender records:  {len(get_tenders())}")
    print(f"📊 Account records: {len(get_accounts())}")