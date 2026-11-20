"""
Permaweld Auto Alert System
Runs daily at 10:05 AM via Windows Task Scheduler
Sends all alerts to MD email
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')
sys.stdout.reconfigure(encoding='utf-8', errors='replace') if hasattr(sys.stdout, 'reconfigure') else None

import os
import smtplib
import pandas as pd
from datetime import datetime
from email.mime.text      import MIMEText
from email.mime.multipart import MIMEMultipart
from dotenv import load_dotenv

load_dotenv()

GMAIL_USER     = os.getenv("GMAIL_USER")
GMAIL_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")
MD_EMAIL       = os.getenv("ALERT_TO_EMAIL")

LOG_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\logs\auto_alert_log.txt"
os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)

def log(msg):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {msg}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_billing():
    try:
        from agents.accounts_agent import _load_billing
        return _load_billing()
    except:
        return pd.DataFrame()


def load_outstanding():
    try:
        from utils.outstanding_loader import load_outstanding
        data = load_outstanding()
        return data.get("sheet1", pd.DataFrame())
    except:
        return pd.DataFrame()


def load_tender():
    try:
        from utils.tender_loader import load_tender_data
        td = load_tender_data()
        frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
        return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    except:
        return pd.DataFrame()


def load_stock():
    try:
        from utils.stock_loader import get_stock_summary
        return get_stock_summary()
    except:
        return {}


def send_email(subject: str, html_body: str) -> bool:
    # Real incident, 2026-11-10 — see agent_core/notifications/
    # live_send_gate.py's own docstring. This script sent 6 real emails
    # overnight via pytest's own test-collection mechanism importing
    # test_auto_alert.py; gating here is the belt-and-suspenders fix
    # (the direct fix is test_auto_alert.py's own move/guard).
    from agent_core.notifications.live_send_gate import is_live_send_enabled

    if not is_live_send_enabled():
        log(f"blocked: live send disabled. Alert: {subject}")
        try:
            from agent_core.notifications.test_mode_outbox import send_test_mode

            send_test_mode(channel="email", to=[MD_EMAIL] if MD_EMAIL else [], subject=subject, body=html_body, source="run_daily_alerts", reason="blocked: live send disabled")
        except Exception:  # noqa: BLE001 — a blocked send must never itself raise
            pass
        return False

    from agent_core.notifications.live_send_gate import is_recipient_allowed

    if not is_recipient_allowed(MD_EMAIL):
        log(f"blocked: not in allowlist. Alert: {subject}")
        try:
            from agent_core.notifications.test_mode_outbox import send_test_mode

            send_test_mode(channel="email", to=[MD_EMAIL] if MD_EMAIL else [], subject=subject, body=html_body, source="run_daily_alerts", reason="blocked: not in allowlist")
        except Exception:  # noqa: BLE001
            pass
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = GMAIL_USER
        msg["To"]      = MD_EMAIL

        full_html = f"""
        <html>
        <body style="font-family:Arial,sans-serif;max-width:700px;margin:0 auto;background:#f5f5f5;padding:20px">

          <!-- Header -->
          <div style="background:linear-gradient(135deg,#1B5E20,#2E7D32);padding:20px 25px;border-radius:10px 10px 0 0">
            <table width="100%"><tr>
              <td><h2 style="color:white;margin:0;font-size:20px">🔧 Permaweld AI</h2>
                  <p style="color:#A5D6A7;margin:3px 0;font-size:12px">Daily Business Alert Report</p></td>
              <td align="right"><p style="color:#A5D6A7;margin:0;font-size:12px">{datetime.now().strftime('%d %B %Y')}<br>{datetime.now().strftime('%I:%M %p')}</p></td>
            </tr></table>
          </div>

          <!-- Body -->
          <div style="background:white;padding:20px 25px;border:1px solid #e0e0e0;border-top:none;border-radius:0 0 10px 10px">
            {html_body}
          </div>

          <!-- Footer -->
          <p style="color:#999;font-size:11px;text-align:center;margin-top:10px">
            Permaweld AI System | Automated Daily Report | Do not reply to this email
          </p>
        </body>
        </html>
        """
        msg.attach(MIMEText(full_html, "html"))

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(GMAIL_USER, GMAIL_PASSWORD)
            server.sendmail(GMAIL_USER, MD_EMAIL, msg.as_string())

        log(f"✅ Email sent: {subject}")
        return True

    except Exception as e:
        log(f"❌ Email error: {e}")
        return False


def build_alert_email():
    """Build complete daily alert HTML"""
    html = ""
    alert_count = 0

    # ── 1. Payment Pending ────────────────────────────────────
    log("Checking billing/payment data...")
    billing = load_billing()
    pending_amt   = 0
    pending_count = 0
    pending_rows  = ""

    if not billing.empty and "payment_status" in billing.columns:
        pend = billing[billing["payment_status"].astype(str).str.lower().isin(["pending","Pending"])]
        pending_count = len(pend)
        if "outstanding_amount" in pend.columns:
            pending_amt = pd.to_numeric(pend["outstanding_amount"], errors="coerce").sum()

        if pending_count > 0:
            alert_count += 1
            if "client_name" in pend.columns and "outstanding_amount" in pend.columns:
                top = pend.groupby("client_name")["outstanding_amount"].sum().nlargest(10)
                for client, amt in top.items():
                    color = "#C62828" if float(amt) > 100000 else "#E65100"
                    pending_rows += f"""
                    <tr>
                      <td style="padding:8px;border-bottom:1px solid #f0f0f0">{client}</td>
                      <td style="padding:8px;border-bottom:1px solid #f0f0f0;color:{color};font-weight:bold">
                        Rs {float(amt):,.0f}
                      </td>
                      <td style="padding:8px;border-bottom:1px solid #f0f0f0">
                        <span style="background:#FFEBEE;color:#C62828;padding:2px 8px;border-radius:10px;font-size:11px">Pending</span>
                      </td>
                    </tr>"""

    html += f"""
    <div style="margin-bottom:20px">
      <div style="background:#FFEBEE;border-left:4px solid #C62828;padding:12px 15px;border-radius:5px;margin-bottom:10px">
        <h3 style="color:#C62828;margin:0;font-size:14px">💸 Payment Pending</h3>
        <p style="margin:4px 0;color:#666;font-size:12px">{pending_count} invoices pending | Total: Rs {pending_amt/100000:.1f}L</p>
      </div>
      {"<table width='100%' style='border-collapse:collapse'><tr style='background:#f8f9fa'><th style='padding:8px;text-align:left;font-size:12px'>Client</th><th style='padding:8px;text-align:left;font-size:12px'>Amount</th><th style='padding:8px;text-align:left;font-size:12px'>Status</th></tr>" + pending_rows + "</table>" if pending_rows else "<p style='color:#2E7D32;font-size:12px'>✅ No pending payments</p>"}
    </div>
    """

    # ── 2. Outstanding Critical ───────────────────────────────
    log("Checking outstanding data...")
    out_df = load_outstanding()
    critical_rows = ""
    critical_count = 0
    critical_amt   = 0

    if not out_df.empty:
        if "aging_category" in out_df.columns:
            critical = out_df[out_df["aging_category"].str.contains("Critical", na=False)]
            high     = out_df[out_df["aging_category"].str.contains("High",     na=False)]
            critical_count = len(critical) + len(high)

            for _, row in critical.iterrows():
                amt  = float(row.get("total_outstanding", 0))
                over = float(row.get("days_360_plus",     0))
                critical_amt += amt
                alert_count  += 1
                critical_rows += f"""
                <tr>
                  <td style="padding:8px;border-bottom:1px solid #f0f0f0">{row.get('client_name','')}</td>
                  <td style="padding:8px;border-bottom:1px solid #f0f0f0;color:#B71C1C;font-weight:bold">Rs {amt:,.0f}</td>
                  <td style="padding:8px;border-bottom:1px solid #f0f0f0;color:#B71C1C">Rs {over:,.0f} (360+ days)</td>
                </tr>"""

            for _, row in high.iterrows():
                amt = float(row.get("total_outstanding", 0))
                critical_amt += amt
                critical_rows += f"""
                <tr>
                  <td style="padding:8px;border-bottom:1px solid #f0f0f0">{row.get('client_name','')}</td>
                  <td style="padding:8px;border-bottom:1px solid #f0f0f0;color:#E65100;font-weight:bold">Rs {amt:,.0f}</td>
                  <td style="padding:8px;border-bottom:1px solid #f0f0f0;color:#E65100">180-360 days</td>
                </tr>"""

    html += f"""
    <div style="margin-bottom:20px">
      <div style="background:#FFF3E0;border-left:4px solid #E65100;padding:12px 15px;border-radius:5px;margin-bottom:10px">
        <h3 style="color:#E65100;margin:0;font-size:14px">🚨 Outstanding — Critical Aging</h3>
        <p style="margin:4px 0;color:#666;font-size:12px">{critical_count} clients | Total: Rs {critical_amt/100000:.1f}L</p>
      </div>
      {"<table width='100%' style='border-collapse:collapse'><tr style='background:#f8f9fa'><th style='padding:8px;text-align:left;font-size:12px'>Client</th><th style='padding:8px;text-align:left;font-size:12px'>Total Outstanding</th><th style='padding:8px;text-align:left;font-size:12px'>Aging</th></tr>" + critical_rows + "</table>" if critical_rows else "<p style='color:#2E7D32;font-size:12px'>✅ No critical outstanding</p>"}
    </div>
    """

    # ── 3. Stock Alerts ───────────────────────────────────────
    log("Checking stock data...")
    LOW_THRESH = 10

    df_stock = pd.DataFrame()
    df_disp  = pd.DataFrame()
    try:
        from utils.stock_loader import load_stock_data, get_dispatch_df
        df_stock = load_stock_data()
        df_disp  = get_dispatch_df()
    except Exception as e:
        log(f"Stock load error: {e}")

    oos_count = low_count = in_stock_count = 0
    stock_rows = ""

    if not df_stock.empty and "current_stock" in df_stock.columns:
        cs = pd.to_numeric(df_stock["current_stock"], errors="coerce").fillna(0)
        oos_df  = df_stock[cs <= 0].copy()
        low_df  = df_stock[(cs > 0) & (cs <= LOW_THRESH)].copy()
        ok_df   = df_stock[cs > LOW_THRESH].copy()
        oos_count      = len(oos_df)
        low_count      = len(low_df)
        in_stock_count = len(ok_df)

        if oos_count > 0:
            alert_count += 1

        TD = "padding:7px 10px;border-bottom:1px solid #f0f0f0"

        for _, row in oos_df.iterrows():
            prod   = row.get("product_name","")
            cat    = row.get("category","")
            pack   = row.get("pack","") or row.get("grade","") or "-"
            qty_in = float(row.get("qty_in", 0) or 0)
            disp   = float(row.get("dispatched", 0) or 0)
            bal    = float(row.get("current_stock", 0) or 0)
            stock_rows += f"""
            <tr style="background:#FFEBEE">
              <td style="{TD}"><b>{prod}</b></td>
              <td style="{TD}">{cat}</td>
              <td style="{TD}">{pack}</td>
              <td style="{TD};text-align:right">{qty_in:,.0f}</td>
              <td style="{TD};text-align:right">{disp:,.0f}</td>
              <td style="{TD};text-align:right;color:#C62828;font-weight:bold">{bal:,.1f}</td>
              <td style="{TD}"><span style="background:#C62828;color:white;padding:2px 8px;border-radius:10px;font-size:11px">OUT OF STOCK</span></td>
            </tr>"""

        for _, row in low_df.iterrows():
            prod   = row.get("product_name","")
            cat    = row.get("category","")
            pack   = row.get("pack","") or row.get("grade","") or "-"
            qty_in = float(row.get("qty_in", 0) or 0)
            disp   = float(row.get("dispatched", 0) or 0)
            bal    = float(row.get("current_stock", 0) or 0)
            stock_rows += f"""
            <tr style="background:#FFF8E1">
              <td style="{TD}"><b>{prod}</b></td>
              <td style="{TD}">{cat}</td>
              <td style="{TD}">{pack}</td>
              <td style="{TD};text-align:right">{qty_in:,.0f}</td>
              <td style="{TD};text-align:right">{disp:,.0f}</td>
              <td style="{TD};text-align:right;color:#E65100;font-weight:bold">{bal:,.1f}</td>
              <td style="{TD}"><span style="background:#FFB300;color:white;padding:2px 8px;border-radius:10px;font-size:11px">LOW STOCK</span></td>
            </tr>"""
    else:
        ss = load_stock()
        oos_count = ss.get("out_of_stock", 0)
        low_count = ss.get("low_stock", 0)
        if isinstance(oos_count, list): oos_count = len(oos_count)
        if isinstance(low_count, list): low_count = len(low_count)
        if oos_count > 0:
            alert_count += 1
            stock_rows = f"<tr><td colspan='7' style='padding:8px;color:#C62828'>{oos_count} products out of stock — open stock_data.xlsx for details</td></tr>"

    stock_table = ""
    if stock_rows:
        stock_table = f"""
        <table width='100%' style='border-collapse:collapse;font-size:12px;margin-bottom:12px'>
          <tr style='background:#1B5E20;color:white'>
            <th style='padding:8px;text-align:left'>Product</th>
            <th style='padding:8px;text-align:left'>Category</th>
            <th style='padding:8px;text-align:left'>Pack/Grade</th>
            <th style='padding:8px;text-align:right'>Stock In</th>
            <th style='padding:8px;text-align:right'>Dispatched</th>
            <th style='padding:8px;text-align:right'>Balance</th>
            <th style='padding:8px;text-align:left'>Status</th>
          </tr>
          {stock_rows}
        </table>"""

    # Recent dispatches (last 15 entries)
    disp_table = ""
    if not df_disp.empty:
        d_rows = ""
        date_col = next((c for c in ["inv_date","dkt_date","delivery_date"] if c in df_disp.columns), None)
        for _, row in df_disp.tail(15).iterrows():
            date     = str(row.get(date_col,"") if date_col else "").split(" ")[0]
            customer = row.get("customer","")
            product  = row.get("product","")
            qty      = float(row.get("qty",0) or 0)
            place    = row.get("delivery_place","")
            d_rows += f"""
            <tr>
              <td style="padding:6px 8px;border-bottom:1px solid #f0f0f0">{date}</td>
              <td style="padding:6px 8px;border-bottom:1px solid #f0f0f0"><b>{customer}</b></td>
              <td style="padding:6px 8px;border-bottom:1px solid #f0f0f0">{product}</td>
              <td style="padding:6px 8px;border-bottom:1px solid #f0f0f0;text-align:right">{qty:,.0f}</td>
              <td style="padding:6px 8px;border-bottom:1px solid #f0f0f0">{place}</td>
            </tr>"""
        if d_rows:
            disp_table = f"""
            <p style="margin:12px 0 6px 0;font-weight:bold;font-size:13px;color:#1B5E20">Recent Dispatches (Last 15)</p>
            <table width='100%' style='border-collapse:collapse;font-size:12px'>
              <tr style='background:#37474F;color:white'>
                <th style='padding:7px;text-align:left'>Date</th>
                <th style='padding:7px;text-align:left'>Customer</th>
                <th style='padding:7px;text-align:left'>Product</th>
                <th style='padding:7px;text-align:right'>Qty</th>
                <th style='padding:7px;text-align:left'>Delivery Place</th>
              </tr>
              {d_rows}
            </table>"""

    html += f"""
    <div style="margin-bottom:20px">
      <div style="background:#FFEBEE;border-left:4px solid #C62828;padding:12px 15px;border-radius:5px;margin-bottom:10px">
        <h3 style="color:#C62828;margin:0;font-size:14px">📦 Stock Status Report</h3>
        <div style="display:flex;gap:20px;margin-top:6px;flex-wrap:wrap">
          <span style="background:#C62828;color:white;padding:3px 10px;border-radius:10px;font-size:12px">OUT OF STOCK: {oos_count}</span>
          <span style="background:#FFB300;color:white;padding:3px 10px;border-radius:10px;font-size:12px">LOW STOCK: {low_count}</span>
          <span style="background:#2E7D32;color:white;padding:3px 10px;border-radius:10px;font-size:12px">IN STOCK: {in_stock_count}</span>
        </div>
      </div>
      {stock_table if stock_table else "<p style='color:#2E7D32;font-size:12px'>All products in stock — no alerts.</p>"}
      {disp_table}
    </div>
    """

    # ── 4. Tender PO Pending ──────────────────────────────────
    log("Checking tender data...")
    tender_df = load_tender()
    tender_rows = ""
    pending_tenders = 0

    if not tender_df.empty and "po_status" in tender_df.columns:
        pending = tender_df[~tender_df["po_status"].astype(str).str.lower().str.contains(
            "order received|received|po received", na=False
        )]
        pending_tenders = len(pending)
        if pending_tenders > 0:
            alert_count += 1
            tv = pd.to_numeric(pending.get("tender_value", pd.Series()), errors="coerce").sum()
            for _, row in pending.head(10).iterrows():
                client = row.get("client_name","")
                status = row.get("po_status","Pending")
                value  = row.get("tender_value", 0)
                if pd.isna(client) or str(client).strip() == "": continue
                tender_rows += f"""
                <tr>
                  <td style="padding:8px;border-bottom:1px solid #f0f0f0">{client}</td>
                  <td style="padding:8px;border-bottom:1px solid #f0f0f0">Rs {float(value):,.0f}</td>
                  <td style="padding:8px;border-bottom:1px solid #f0f0f0">
                    <span style="background:#FFF8E1;color:#E65100;padding:2px 8px;border-radius:10px;font-size:11px">{status}</span>
                  </td>
                </tr>"""

    html += f"""
    <div style="margin-bottom:20px">
      <div style="background:#FFF8E1;border-left:4px solid #FFB300;padding:12px 15px;border-radius:5px;margin-bottom:10px">
        <h3 style="color:#E65100;margin:0;font-size:14px">📝 Tender PO Pending</h3>
        <p style="margin:4px 0;color:#666;font-size:12px">{pending_tenders} tenders awaiting PO</p>
      </div>
      {"<table width='100%' style='border-collapse:collapse'><tr style='background:#f8f9fa'><th style='padding:8px;text-align:left;font-size:12px'>Client</th><th style='padding:8px;text-align:left;font-size:12px'>Value</th><th style='padding:8px;text-align:left;font-size:12px'>PO Status</th></tr>" + tender_rows + "</table>" if tender_rows else "<p style='color:#2E7D32;font-size:12px'>✅ All tenders have PO</p>"}
    </div>
    """

    # ── 5. Tender Submission Deadlines ───────────────────────
    log("Checking tender submission deadlines...")
    SUBMISSION_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk2_tender\tender_submissions.xlsx"
    deadline_rows   = ""
    deadline_count  = 0

    try:
        if os.path.exists(SUBMISSION_FILE):
            sub_df = pd.read_excel(SUBMISSION_FILE)
            if not sub_df.empty and "Deadline" in sub_df.columns:
                sub_df["Deadline"] = pd.to_datetime(sub_df["Deadline"], errors="coerce")
                today = pd.Timestamp.today().normalize()

                # Overdue
                overdue_sub = sub_df[
                    (sub_df["Deadline"] < today) &
                    (sub_df["Submission Status"].astype(str).str.lower() != "submitted")
                ] if "Submission Status" in sub_df.columns else pd.DataFrame()

                # Due in 7 days
                due_soon = sub_df[
                    (sub_df["Deadline"] >= today) &
                    (sub_df["Deadline"] <= today + pd.Timedelta(days=7)) &
                    (sub_df["Submission Status"].astype(str).str.lower() != "submitted")
                ] if "Submission Status" in sub_df.columns else pd.DataFrame()

                deadline_count = len(overdue_sub) + len(due_soon)

                for _, row in overdue_sub.iterrows():
                    days_ago = (today - row["Deadline"]).days
                    alert_count += 1
                    deadline_rows += f"""
                    <tr style="background:#FFEBEE">
                      <td style="padding:8px"><b>{row.get('Client Name','')}</b></td>
                      <td style="padding:8px">{row.get('Tender Ref','')}</td>
                      <td style="padding:8px;color:#C62828"><b>OVERDUE ({days_ago}d ago)</b></td>
                      <td style="padding:8px">{row["Deadline"].strftime("%d-%b-%Y")}</td>
                    </tr>"""

                for _, row in due_soon.iterrows():
                    days_left = (row["Deadline"] - today).days
                    color = "#FFEBEE" if days_left <= 2 else "#FFF8E1"
                    alert_count += 1
                    deadline_rows += f"""
                    <tr style="background:{color}">
                      <td style="padding:8px"><b>{row.get('Client Name','')}</b></td>
                      <td style="padding:8px">{row.get('Tender Ref','')}</td>
                      <td style="padding:8px;color:#E65100"><b>{days_left} day(s) left</b></td>
                      <td style="padding:8px">{row["Deadline"].strftime("%d-%b-%Y")}</td>
                    </tr>"""
    except Exception as e:
        log(f"Submission deadline check error: {e}")

    html += f"""
    <div style="margin-bottom:20px">
      <div style="background:#EDE7F6;border-left:4px solid #7B1FA2;padding:12px 15px;border-radius:5px;margin-bottom:10px">
        <h3 style="color:#7B1FA2;margin:0;font-size:14px">⏰ Tender Submission Deadlines</h3>
        <p style="margin:4px 0;color:#666;font-size:12px">{deadline_count} deadline(s) need attention</p>
      </div>
      {"<table width='100%' style='border-collapse:collapse'><tr style='background:#f8f9fa'><th style='padding:8px;text-align:left;font-size:12px'>Client</th><th style='padding:8px;text-align:left;font-size:12px'>Ref No</th><th style='padding:8px;text-align:left;font-size:12px'>Status</th><th style='padding:8px;text-align:left;font-size:12px'>Deadline</th></tr>" + deadline_rows + "</table>" if deadline_rows else "<p style='color:#2E7D32;font-size:12px'>✅ No upcoming submission deadlines</p>"}
    </div>
    """

    # ── Summary Banner ────────────────────────────────────────
    color = "#C62828" if alert_count > 5 else "#E65100" if alert_count > 0 else "#2E7D32"
    status_text = "Action Required" if alert_count > 0 else "All Clear"

    summary = f"""
    <div style="background:{color};color:white;padding:15px;border-radius:8px;text-align:center;margin-bottom:20px">
      <h2 style="margin:0;font-size:18px">{'🚨' if alert_count>0 else '✅'} {status_text}</h2>
      <p style="margin:5px 0;font-size:13px">{alert_count} alert(s) require your attention today</p>
    </div>
    """

    # Dashboard link
    footer_html = """
    <div style="background:#E8F5E9;padding:12px;border-radius:8px;text-align:center;margin-top:15px">
      <p style="margin:0;color:#1B5E20;font-size:12px">
        📊 <strong>View full details:</strong> Open Permaweld AI Dashboard → localhost:8501
      </p>
    </div>
    """

    return summary + html + footer_html, alert_count


def build_whatsapp_alert():
    """Build comprehensive WhatsApp text alert with all data."""
    now_str = datetime.now().strftime("%d %b %Y, %I:%M %p")
    lines = [
        "🔧 *PERMAWELD AI — DAILY ALERT*",
        f"📅 {now_str}",
        "=" * 32,
    ]

    # ── 1. Payment Pending ────────────────────────────────
    try:
        billing = load_billing()
        if not billing.empty and "payment_status" in billing.columns:
            pend = billing[billing["payment_status"].astype(str).str.lower().isin(["pending","Pending"])]
            pend_count = len(pend)
            pend_amt = 0
            if "outstanding_amount" in pend.columns:
                pend_amt = pd.to_numeric(pend["outstanding_amount"], errors="coerce").sum()
            lines.append(f"\n💸 *PAYMENT PENDING — {pend_count} invoices | Rs {pend_amt/100000:.2f}L*")
            if pend_count > 0 and "client_name" in pend.columns and "outstanding_amount" in pend.columns:
                top = pend.groupby("client_name")["outstanding_amount"].sum().nlargest(6)
                for client, amt in top.items():
                    lines.append(f"  • {client}: Rs {float(amt):,.0f}")
            else:
                lines.append("  ✅ No pending payments")
    except Exception as e:
        lines.append(f"\n💸 Payment data error: {e}")

    # ── 2. Outstanding ────────────────────────────────────
    try:
        out_df = load_outstanding()
        if not out_df.empty and "aging_category" in out_df.columns:
            crit = out_df[out_df["aging_category"].str.contains("Critical", na=False)]
            high = out_df[out_df["aging_category"].str.contains("High", na=False)]
            total_out = pd.to_numeric(
                out_df.get("total_outstanding", out_df.get("pending_amount", pd.Series())),
                errors="coerce"
            ).sum()
            lines.append(f"\n🚨 *OUTSTANDING CLIENTS*")
            lines.append(f"  Critical (360+ days): {len(crit)} clients")
            lines.append(f"  High Risk (180+ days): {len(high)} clients")
            lines.append(f"  Total Outstanding: Rs {total_out/100000:.2f}L")
            if not crit.empty and "client_name" in crit.columns:
                for _, row in crit.head(5).iterrows():
                    amt = float(row.get("total_outstanding", row.get("pending_amount", 0)) or 0)
                    lines.append(f"  🔴 {row.get('client_name','')}: Rs {amt:,.0f}")
            if not high.empty and "client_name" in high.columns:
                for _, row in high.head(3).iterrows():
                    amt = float(row.get("total_outstanding", row.get("pending_amount", 0)) or 0)
                    lines.append(f"  🟠 {row.get('client_name','')}: Rs {amt:,.0f}")
        else:
            lines.append("\n🚨 *OUTSTANDING:* ✅ No critical outstanding")
    except Exception as e:
        lines.append(f"\n🚨 Outstanding error: {e}")

    # ── 3. Stock ──────────────────────────────────────────
    try:
        LOW_THRESH = 10
        df_stock = pd.DataFrame()
        try:
            from utils.stock_loader import load_stock_data
            df_stock = load_stock_data()
        except: pass

        if not df_stock.empty and "current_stock" in df_stock.columns:
            cs = pd.to_numeric(df_stock["current_stock"], errors="coerce").fillna(0)
            oos_df = df_stock[cs <= 0]
            low_df = df_stock[(cs > 0) & (cs <= LOW_THRESH)]
            ok_cnt = int((cs > LOW_THRESH).sum())
            lines.append(f"\n📦 *STOCK STATUS*")
            lines.append(f"  ✅ In Stock: {ok_cnt} products")
            lines.append(f"  ⚠️ Low Stock: {len(low_df)} products")
            lines.append(f"  ❌ Out of Stock: {len(oos_df)} products")
            if not oos_df.empty:
                lines.append("  *Out of Stock Items:*")
                for _, row in oos_df.head(8).iterrows():
                    cat  = row.get("category", "")
                    prod = row.get("product_name", "")
                    lines.append(f"    ❌ [{cat}] {prod}")
            if not low_df.empty:
                lines.append("  *Low Stock Items:*")
                for _, row in low_df.head(5).iterrows():
                    cat  = row.get("category", "")
                    prod = row.get("product_name", "")
                    bal  = float(row.get("current_stock", 0) or 0)
                    lines.append(f"    ⚠️ [{cat}] {prod} — Bal: {bal:.0f}")
        else:
            ss = load_stock()
            oos = ss.get("out_of_stock", 0)
            low = ss.get("low_stock", 0)
            oos = len(oos) if isinstance(oos, list) else int(oos or 0)
            low = len(low) if isinstance(low, list) else int(low or 0)
            lines.append(f"\n📦 *STOCK:* {oos} OOS | {low} Low")
    except Exception as e:
        lines.append(f"\n📦 Stock error: {e}")

    # ── 4. Tender PO Pending ──────────────────────────────
    try:
        tender_df = load_tender()
        if not tender_df.empty and "po_status" in tender_df.columns:
            pending = tender_df[~tender_df["po_status"].astype(str).str.lower().str.contains(
                "order received|received|po received", na=False
            )]
            lines.append(f"\n📝 *TENDER PO PENDING — {len(pending)} tenders*")
            if not pending.empty:
                for _, row in pending.head(6).iterrows():
                    client = row.get("client_name", "")
                    val    = float(row.get("tender_value", 0) or 0)
                    status = row.get("po_status", "Pending")
                    if str(client).strip():
                        lines.append(f"  • {client}: Rs {val:,.0f} [{status}]")
            else:
                lines.append("  ✅ All tenders have PO")
    except Exception as e:
        lines.append(f"\n📝 Tender error: {e}")

    # ── 5. Recent Dispatches ──────────────────────────────
    try:
        from utils.stock_loader import get_dispatch_df
        df_disp = get_dispatch_df()
        if not df_disp.empty:
            lines.append(f"\n🚚 *RECENT DISPATCHES (Last 5)*")
            date_col = next((c for c in ["inv_date","dkt_date","delivery_date"] if c in df_disp.columns), None)
            for _, row in df_disp.tail(5).iterrows():
                date = str(row.get(date_col,"") if date_col else "")[:10]
                cust = row.get("customer","")
                prod = row.get("product","")
                qty  = float(row.get("qty",0) or 0)
                lines.append(f"  • {date} | {cust} | {prod} | Qty:{qty:.0f}")
    except: pass

    lines += [
        "",
        "=" * 32,
        "📱 Dashboard: localhost:8501",
        "📧 Full PDF Report: Check Email"
    ]
    return "\n".join(lines)


def send_whatsapp_alert(text):
    """Send WhatsApp alert using configured provider."""
    try:
        from utils.whatsapp_sender import send_whatsapp as _wa_send, get_setup_status
        status = get_setup_status()
        if not status["any_configured"]:
            log("WhatsApp not configured — skipping")
            return False
        # Twilio has 1600 char limit per message — split if needed
        if len(text) > 1550:
            chunks = [text[i:i+1550] for i in range(0, len(text), 1550)]
            for i, chunk in enumerate(chunks):
                prefix = f"[{i+1}/{len(chunks)}] " if len(chunks) > 1 else ""
                result = _wa_send(prefix + chunk)
                if not result["success"]:
                    log(f"WhatsApp chunk {i+1} failed: {result['message']}")
                    return False
            log(f"WhatsApp sent in {len(chunks)} part(s)")
            return True
        else:
            result = _wa_send(text)
            if result["success"]:
                log(f"WhatsApp sent via {result.get('provider','')}")
                return True
            else:
                log(f"WhatsApp failed: {result['message']}")
                return False
    except Exception as e:
        log(f"WhatsApp error: {e}")
        return False


def run():
    log("=" * 50)
    log("PERMAWELD AUTO ALERT — Starting...")
    log("=" * 50)

    if not GMAIL_USER or not GMAIL_PASSWORD or not MD_EMAIL:
        log("❌ Email credentials missing in .env file!")
        log("   Add: GMAIL_USER, GMAIL_APP_PASSWORD, ALERT_TO_EMAIL")
        return False

    try:
        html_body, alert_count = build_alert_email()
        subject = f"{'🚨' if alert_count>0 else '✅'} Permaweld Daily Alert — {datetime.now().strftime('%d %b %Y')} | {alert_count} Alert(s)"

        # Send Email (with full HTML + PDF-quality report)
        email_ok = send_email(subject, html_body)
        if email_ok:
            log(f"✅ Email sent! {alert_count} alerts found.")
        else:
            log("❌ Email failed!")

        # Send WhatsApp (full text report with all details)
        log("Building WhatsApp alert...")
        wa_text = build_whatsapp_alert()
        wa_ok = send_whatsapp_alert(wa_text)

        return email_ok

    except Exception as e:
        log(f"❌ Error: {e}")
        return False


if __name__ == "__main__":
    run()