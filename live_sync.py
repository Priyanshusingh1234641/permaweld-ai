"""
Permaweld Phase 8 — Live Tally Sync System
Auto syncs Tally data every hour/daily
Features: Today's sales, current stock, overdue alerts, FX alerts
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import os
import json
import time
import schedule
import threading
import sqlite3
import pandas as pd
from datetime import datetime, timedelta
from utils.ai_helper import ask_claude

DB_PATH      = r"C:\Users\rajpu\Desktop\permaweld_ai\data\permaweld.db"
TALLY_DIR    = r"C:\Users\rajpu\Desktop\permaweld_ai\data\tally_exports"
SYNC_LOG     = r"C:\Users\rajpu\Desktop\permaweld_ai\data\sync_status.json"

os.makedirs(TALLY_DIR, exist_ok=True)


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
# SYNC STATUS
# ════════════════════════════════════════════════════════════
def save_sync_status(status: dict):
    try:
        with open(SYNC_LOG, "w") as f:
            json.dump(status, f, indent=2, default=str)
    except: pass


def load_sync_status() -> dict:
    try:
        if os.path.exists(SYNC_LOG):
            with open(SYNC_LOG, "r") as f:
                return json.load(f)
    except: pass
    return {"last_sync": "Never", "status": "unknown", "records": {}}


# ════════════════════════════════════════════════════════════
# AUTO SYNC
# ════════════════════════════════════════════════════════════
def run_sync() -> dict:
    """Run complete sync from Tally export files"""
    print(f"\n🔄 Auto Sync Started: {datetime.now().strftime('%d-%b-%Y %H:%M')}")

    results = {"timestamp": datetime.now().isoformat(), "records": {}, "alerts": []}

    try:
        from database_builder import (
            create_tables, load_sales_to_db, load_stock_to_db,
            load_outstanding_to_db, load_fx_rate
        )

        create_tables()

        # Check if files exist and are fresh
        files_status = {}
        for fname in ["tally_sales.xlsx", "tally_stock.xlsx", "tally_outstanding.xlsx"]:
            fpath = os.path.join(TALLY_DIR, fname)
            if os.path.exists(fpath):
                mtime    = os.path.getmtime(fpath)
                age_hrs  = (time.time() - mtime) / 3600
                files_status[fname] = {
                    "exists":  True,
                    "age_hrs": round(age_hrs, 1),
                    "fresh":   age_hrs < 24
                }
            else:
                files_status[fname] = {"exists": False}

        results["files"] = files_status

        # Sync each table
        s1 = load_sales_to_db()
        s2 = load_stock_to_db()
        s3 = load_outstanding_to_db()
        s4 = load_fx_rate()

        results["records"] = {
            "sales":       s1,
            "stock":       s2,
            "outstanding": s3,
            "usd_inr":     s4
        }
        results["status"] = "success"

        # Generate alerts
        alerts = generate_live_alerts()
        results["alerts"] = alerts

        print(f"✅ Sync complete! Sales:{s1} Stock:{s2} Outstanding:{s3}")

    except Exception as e:
        results["status"] = "error"
        results["error"]  = str(e)
        print(f"❌ Sync error: {e}")

    # Save status
    save_sync_status(results)
    return results


def generate_live_alerts() -> list:
    """Generate real-time alerts from database"""
    alerts = []

    # Outstanding alerts
    try:
        critical = query_db("""
            SELECT customer_name, SUM(pending_amt) as amt, MAX(overdue_days) as days
            FROM outstanding
            WHERE overdue_days > 45
            GROUP BY customer_name
            ORDER BY amt DESC
            LIMIT 5
        """)
        for _, row in critical.iterrows():
            alerts.append({
                "type":     "PAYMENT_CRITICAL",
                "priority": "CRITICAL",
                "message":  f"{row['customer_name']} — Rs {row['amt']:,.0f} overdue {row['days']:.0f} days",
                "action":   f"Call {row['customer_name']} immediately"
            })
    except: pass

    # Stock alerts
    try:
        oos = query_db("SELECT product_name, category FROM stock WHERE closing_bal <= 0 LIMIT 5")
        for _, row in oos.iterrows():
            alerts.append({
                "type":     "OUT_OF_STOCK",
                "priority": "CRITICAL",
                "message":  f"{row['product_name']} — OUT OF STOCK!",
                "action":   "Place order immediately"
            })

        low = query_db("""
            SELECT product_name, closing_bal FROM stock
            WHERE closing_bal > 0 AND closing_bal <= 5
            LIMIT 5
        """)
        for _, row in low.iterrows():
            alerts.append({
                "type":     "LOW_STOCK",
                "priority": "HIGH",
                "message":  f"{row['product_name']} — Only {row['closing_bal']:.0f} left!",
                "action":   "Reorder soon"
            })
    except: pass

    # FX alert
    try:
        fx = query_db("SELECT rate_inr FROM fx_rates ORDER BY id DESC LIMIT 1")
        if not fx.empty:
            rate = float(fx["rate_inr"].iloc[0])
            if rate > 95:
                alerts.append({
                    "type":     "FX_HIGH",
                    "priority": "HIGH",
                    "message":  f"USD/INR = ₹{rate:.2f} — Import costs HIGH!",
                    "action":   "Review pricing — consider placing orders now"
                })
    except: pass

    return alerts


# ════════════════════════════════════════════════════════════
# SCHEDULER
# ════════════════════════════════════════════════════════════
_sync_thread = None
_scheduler_running = False


def start_scheduler(sync_interval_hours: int = 1):
    """Start background sync scheduler"""
    global _scheduler_running, _sync_thread

    if _scheduler_running:
        print("Scheduler already running!")
        return

    def run_schedule():
        global _scheduler_running
        schedule.every(sync_interval_hours).hours.do(run_sync)
        schedule.every().day.at("08:00").do(run_sync)  # Daily 8 AM
        _scheduler_running = True
        print(f"✅ Scheduler started — sync every {sync_interval_hours} hour(s)")
        while _scheduler_running:
            schedule.run_pending()
            time.sleep(60)

    _sync_thread = threading.Thread(target=run_schedule, daemon=True)
    _sync_thread.start()


def stop_scheduler():
    global _scheduler_running
    _scheduler_running = False
    schedule.clear()
    print("⏹️ Scheduler stopped")


# ════════════════════════════════════════════════════════════
# LIVE DASHBOARD DATA
# ════════════════════════════════════════════════════════════
def get_today_summary() -> dict:
    """Get today's business summary"""
    today = datetime.now().strftime("%Y-%m-%d")

    try:
        today_sales = query_db("""
            SELECT COUNT(*) as txns, SUM(amount) as revenue,
                   COUNT(DISTINCT customer_name) as customers
            FROM sales WHERE date = ?
        """, (today,))

        recent_sales = query_db("""
            SELECT date, customer_name, amount
            FROM sales
            WHERE date >= date('now', '-7 days')
            ORDER BY date DESC LIMIT 10
        """)

        total_out = query_db("SELECT SUM(pending_amt) as total FROM outstanding")
        fx_rate   = query_db("SELECT rate_inr FROM fx_rates ORDER BY id DESC LIMIT 1")

        return {
            "today_revenue":  float(today_sales["revenue"].iloc[0] or 0),
            "today_txns":     int(today_sales["txns"].iloc[0] or 0),
            "today_customers":int(today_sales["customers"].iloc[0] or 0),
            "recent_sales":   recent_sales,
            "total_outstanding": float(total_out["total"].iloc[0] or 0),
            "usd_inr":        float(fx_rate["rate_inr"].iloc[0]) if not fx_rate.empty else 96.13,
        }
    except Exception as e:
        return {"error": str(e)}


def get_live_status() -> dict:
    """Get live system status"""
    sync_status = load_sync_status()
    alerts      = generate_live_alerts()

    return {
        "sync_status":    sync_status,
        "alerts":         alerts,
        "critical_count": len([a for a in alerts if a.get("priority") == "CRITICAL"]),
        "high_count":     len([a for a in alerts if a.get("priority") == "HIGH"]),
        "last_sync":      sync_status.get("timestamp", "Never"),
    }


if __name__ == "__main__":
    print("=== Phase 8: Live Tally Sync ===\n")

    # Run initial sync
    results = run_sync()
    print(f"\nSync Status: {results['status']}")
    print(f"Records: {results['records']}")
    print(f"\nAlerts ({len(results['alerts'])}):")
    for alert in results["alerts"]:
        print(f"  [{alert['priority']}] {alert['message']}")

    print("\nToday's Summary:")
    summary = get_today_summary()
    print(json.dumps(summary, indent=2, default=str))