"""
Permaweld Evening Summary
Runs daily at 7:00 PM via Windows Task Scheduler
Sends today's business summary via WhatsApp + Email to MD
"""
import sys
sys.path.insert(0, r'C:\Users\rajpu\Desktop\permaweld_ai')
sys.stdout.reconfigure(encoding='utf-8', errors='replace') if hasattr(sys.stdout, 'reconfigure') else None

import os
import json
import smtplib
import urllib.request
import urllib.parse
import pandas as pd
from datetime import datetime, date
from email.mime.text      import MIMEText
from email.mime.multipart import MIMEMultipart
from dotenv import load_dotenv

load_dotenv()

GMAIL_USER     = os.getenv("GMAIL_USER", "")
GMAIL_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
MD_EMAIL       = os.getenv("ALERT_TO_EMAIL", "")
WA_PHONE       = os.getenv("WHATSAPP_PHONE", "")
WA_APIKEY      = os.getenv("WHATSAPP_APIKEY", "")
# Will use utils/whatsapp_sender.py which tries Green API then CallMeBot
LOG_FILE       = r"C:\Users\rajpu\Desktop\permaweld_ai\logs\evening_summary_log.txt"
os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)

TODAY = date.today().strftime("%Y-%m-%d")
NOW   = datetime.now().strftime("%d %b %Y, %I:%M %p")


def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


# ── Data Loaders ──────────────────────────────────────────────────────────────

def _today_sales():
    """Get today's sales total from Excel sales register."""
    try:
        sales_dir = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk1_sales"
        for fname in os.listdir(sales_dir):
            if fname.endswith(".xlsx"):
                xl = pd.ExcelFile(os.path.join(sales_dir, fname))
                dfs = []
                for sh in xl.sheet_names:
                    try:
                        df = xl.parse(sh)
                        dfs.append(df)
                    except: pass
                if dfs:
                    all_df = pd.concat(dfs, ignore_index=True)
                    date_col = next((c for c in all_df.columns if "date" in str(c).lower()), None)
                    val_col  = next((c for c in all_df.columns if "value" in str(c).lower() or "amount" in str(c).lower()), None)
                    if date_col and val_col:
                        all_df[date_col] = pd.to_datetime(all_df[date_col], errors="coerce")
                        today_df = all_df[all_df[date_col].dt.date == date.today()]
                        today_total = pd.to_numeric(today_df[val_col], errors="coerce").sum()
                        return len(today_df), float(today_total)
    except Exception as e:
        log(f"Sales load error: {e}")
    return 0, 0.0


def _invoices_created_today():
    """Count invoices created today from sales_invoices.json."""
    try:
        fpath = r"C:\Users\rajpu\Desktop\permaweld_ai\data\sales_invoices.json"
        if os.path.exists(fpath):
            with open(fpath, encoding="utf-8") as f:
                invs = json.load(f)
            return [i for i in invs if str(i.get("invoice_date",""))[:10] == TODAY or
                    str(i.get("created_at",""))[:10] == TODAY]
    except: pass
    return []


def _stock_alerts():
    """Get stock alert counts."""
    try:
        from utils.stock_loader import get_stock_summary
        ss = get_stock_summary()
        oos = ss.get("out_of_stock", [])
        low = ss.get("low_stock", [])
        oos_n = len(oos) if isinstance(oos, list) else int(oos or 0)
        low_n = len(low) if isinstance(low, list) else int(low or 0)
        return oos_n, low_n
    except: pass
    return 0, 0


def _outstanding_summary():
    """Get outstanding total."""
    try:
        from smart_accounts import load_outstanding
        df = load_outstanding()
        if not df.empty and "pending_amount" in df.columns:
            total = float(pd.to_numeric(df["pending_amount"], errors="coerce").sum())
            count = len(df[pd.to_numeric(df["pending_amount"], errors="coerce") > 0])
            return count, total
    except: pass
    try:
        from utils.billing_loader import load_billing
        df = load_billing()
        if not df.empty and "payment_status" in df.columns:
            pend = df[df["payment_status"].astype(str).str.lower() == "pending"]
            total = float(pd.to_numeric(pend.get("outstanding_amount", pd.Series()), errors="coerce").sum())
            return len(pend), total
    except: pass
    return 0, 0.0


def _tenders_today():
    """Count tenders saved/updated today."""
    try:
        fpath = r"C:\Users\rajpu\Desktop\permaweld_ai\data\tenders.json"
        if os.path.exists(fpath):
            with open(fpath, encoding="utf-8") as f:
                tenders = json.load(f)
            won_today = [t for t in tenders if t.get("status") == "Won" and
                         str(t.get("date", ""))[:10] == TODAY]
            return len(tenders), len(won_today)
    except: pass
    return 0, 0


# ── Build Summary Text ────────────────────────────────────────────────────────

def build_summary():
    log("Loading today's sales...")
    sale_rows, sale_total = _today_sales()

    log("Loading invoices...")
    todays_invs = _invoices_created_today()

    log("Loading stock alerts...")
    oos_n, low_n = _stock_alerts()

    log("Loading outstanding...")
    out_count, out_total = _outstanding_summary()

    log("Loading tenders...")
    total_tenders, won_today = _tenders_today()

    # Load detailed data for WhatsApp
    _oos_list, _low_list, _out_clients, _pend_invs = [], [], [], []
    try:
        from utils.stock_loader import load_stock_data
        import pandas as _pd2
        _sdf = load_stock_data()
        if not _sdf.empty and "current_stock" in _sdf.columns:
            _cs = _pd2.to_numeric(_sdf["current_stock"], errors="coerce").fillna(0)
            _oos_list = _sdf[_cs <= 0]["product_name"].dropna().tolist()[:6]
            _low_list = _sdf[(_cs > 0) & (_cs <= 10)]["product_name"].dropna().tolist()[:4]
    except: pass
    try:
        from smart_accounts import load_outstanding
        _odf = load_outstanding()
        if not _odf.empty and "client_name" in _odf.columns and "pending_amount" in _odf.columns:
            _odf["pending_amount"] = _pd2.to_numeric(_odf["pending_amount"], errors="coerce").fillna(0)
            _out_clients = _odf[_odf["pending_amount"] > 0].nlargest(4, "pending_amount")[["client_name","pending_amount"]].values.tolist()
    except: pass
    try:
        from alerts.alert_agent import AlertAgent
        _bill = AlertAgent()._load_billing()
        if not _bill.empty and "payment_status" in _bill.columns:
            _pend_df = _bill[_bill["payment_status"].astype(str).str.lower() == "pending"]
            if "client_name" in _pend_df.columns and "outstanding_amount" in _pend_df.columns:
                import pandas as _pd3
                _pend_invs = _pend_df.groupby("client_name")["outstanding_amount"].sum().nlargest(4).reset_index().values.tolist()
    except: pass

    # Build detailed WhatsApp message
    wa_lines = [
        f"🔧 *PERMAWELD AI REPORT*",
        f"📅 {NOW}",
        f"{'='*30}",
        "",
        f"📊 *TODAY'S BUSINESS*",
        f"  💰 Sales: Rs {sale_total/100000:.2f}L ({sale_rows} entries)",
        f"  🧾 Invoices Created: {len(todays_invs)}",
        f"  🏆 Tenders Won Today: {won_today}",
    ]

    if todays_invs:
        wa_lines.append("")
        wa_lines.append("🧾 *TODAY'S INVOICES*")
        for inv in todays_invs[:4]:
            wa_lines.append(f"  • {inv.get('invoice_no','')} — {inv.get('client_name','')} | Rs {float(inv.get('grand_total',0)):,.0f}")

    wa_lines += ["", f"{'='*30}", "", f"⚠️ *PENDING ACTIONS*"]

    if _pend_invs:
        wa_lines.append(f"💸 *Payment Pending ({len(_pend_invs)} clients):*")
        for client, amt in _pend_invs:
            wa_lines.append(f"  • {client}: Rs {float(amt):,.0f}")

    if out_count > 0 and _out_clients:
        wa_lines.append(f"\n🚨 *Outstanding ({out_count} clients | Rs {out_total/100000:.1f}L):*")
        for row in _out_clients:
            wa_lines.append(f"  • {row[0]}: Rs {float(row[1]):,.0f}")
    elif out_count > 0:
        wa_lines.append(f"🚨 Outstanding: {out_count} clients | Rs {out_total/100000:.1f}L")

    if _oos_list:
        wa_lines.append(f"\n❌ *OUT OF STOCK ({len(_oos_list)}+):*")
        for p in _oos_list:
            wa_lines.append(f"  • {p}")

    if _low_list:
        wa_lines.append(f"\n⚠️ *LOW STOCK ({low_n}):*")
        for p in _low_list:
            wa_lines.append(f"  • {p}")

    if not _pend_invs and out_count == 0 and not _oos_list:
        wa_lines.append("  ✅ All clear — no pending actions!")

    wa_lines += ["", f"{'='*30}", "📱 Dashboard: localhost:8501"]
    wa_text = "\n".join(wa_lines)

    # Email HTML (detailed)
    status_color = "#C62828" if (oos_n > 0 or out_count > 5) else "#2E7D32"
    html = f"""
    <div style="background:{status_color};color:white;padding:15px;border-radius:8px;text-align:center;margin-bottom:20px">
      <h2 style="margin:0;font-size:18px">{'🌆' if datetime.now().hour >= 17 else '🌇'} Evening Business Summary</h2>
      <p style="margin:5px 0;font-size:13px">{NOW}</p>
    </div>

    <table width="100%" cellpadding="0" cellspacing="10" style="margin-bottom:20px">
      <tr>
        <td width="25%" style="background:#E8F5E9;padding:15px;border-radius:8px;text-align:center">
          <div style="font-size:22px;font-weight:bold;color:#1B5E20">Rs {sale_total/100000:.1f}L</div>
          <div style="font-size:12px;color:#555">Today's Sales</div>
          <div style="font-size:11px;color:#888">{sale_rows} entries</div>
        </td>
        <td width="25%" style="background:#E3F2FD;padding:15px;border-radius:8px;text-align:center">
          <div style="font-size:22px;font-weight:bold;color:#1565C0">{len(todays_invs)}</div>
          <div style="font-size:12px;color:#555">Invoices Today</div>
        </td>
        <td width="25%" style="background:#{'FFEBEE' if oos_n>0 else 'E8F5E9'};padding:15px;border-radius:8px;text-align:center">
          <div style="font-size:22px;font-weight:bold;color:#{'C62828' if oos_n>0 else '2E7D32'}">{oos_n}</div>
          <div style="font-size:12px;color:#555">Out of Stock</div>
          <div style="font-size:11px;color:#888">{low_n} low stock</div>
        </td>
        <td width="25%" style="background:#{'FFEBEE' if out_count>5 else 'FFF8E1'};padding:15px;border-radius:8px;text-align:center">
          <div style="font-size:22px;font-weight:bold;color:#{'C62828' if out_count>5 else 'E65100'}">Rs {out_total/100000:.1f}L</div>
          <div style="font-size:12px;color:#555">Outstanding</div>
          <div style="font-size:11px;color:#888">{out_count} clients</div>
        </td>
      </tr>
    </table>

    <div style="background:#F5F5F5;padding:15px;border-radius:8px;margin-bottom:15px">
      <h3 style="color:#333;margin:0 0 10px;font-size:14px">📋 Today's Invoices</h3>
      {''.join([f"<p style='margin:4px 0;font-size:12px'>• Invoice <b>{i.get('invoice_no','')}</b> — {i.get('client_name','')} | Rs {float(i.get('grand_total',0)):,.0f}</p>" for i in todays_invs[:10]]) if todays_invs else "<p style='color:#888;font-size:12px'>No invoices created today.</p>"}
    </div>

    <div style="background:#E8F5E9;padding:12px;border-radius:8px;text-align:center">
      <p style="margin:0;color:#1B5E20;font-size:12px">
        View full dashboard: <b>localhost:8501</b>
      </p>
    </div>
    """

    return wa_text, html, {
        "sale_rows": sale_rows, "sale_total": sale_total,
        "invoices": len(todays_invs), "oos": oos_n, "low": low_n,
        "out_count": out_count, "out_total": out_total,
        "won_today": won_today
    }


# ── Senders ───────────────────────────────────────────────────────────────────

def send_whatsapp(text):
    try:
        from utils.whatsapp_sender import send_whatsapp as _wa_send, get_setup_status
        status = get_setup_status()
        if not status["any_configured"]:
            log("WhatsApp not configured — add GREENAPI_ID+GREENAPI_TOKEN+WHATSAPP_TO in .env")
            return False
        result = _wa_send(text)
        if result["success"]:
            log(f"WhatsApp sent via {result.get('provider','')}: {result['message']}")
            return True
        else:
            log(f"WhatsApp failed ({result.get('provider','')}): {result['message']}")
            return False
    except Exception as e:
        log(f"WhatsApp error: {e}")
        return False


def send_email(html_body, stats):
    # Real incident, 2026-11-10 — see agent_core/notifications/
    # live_send_gate.py's own docstring.
    from agent_core.notifications.live_send_gate import is_live_send_enabled

    subject = f"🌆 Permaweld Evening Report | {date.today().strftime('%d %b %Y')} | Sales: Rs {stats['sale_total']/100000:.1f}L | Outstanding: {stats['out_count']} clients"
    if not is_live_send_enabled():
        log(f"blocked: live send disabled. Report: {subject}")
        try:
            from agent_core.notifications.test_mode_outbox import send_test_mode

            send_test_mode(channel="email", to=[MD_EMAIL] if MD_EMAIL else [], subject=subject, body=html_body, source="run_evening_summary", reason="blocked: live send disabled")
        except Exception:  # noqa: BLE001 — a blocked send must never itself raise
            pass
        return False

    from agent_core.notifications.live_send_gate import is_recipient_allowed

    if not is_recipient_allowed(MD_EMAIL):
        log(f"blocked: not in allowlist. Report: {subject}")
        try:
            from agent_core.notifications.test_mode_outbox import send_test_mode

            send_test_mode(channel="email", to=[MD_EMAIL] if MD_EMAIL else [], subject=subject, body=html_body, source="run_evening_summary", reason="blocked: not in allowlist")
        except Exception:  # noqa: BLE001
            pass
        return False

    if not GMAIL_USER or not GMAIL_PASSWORD or not MD_EMAIL:
        log("Email not configured")
        return False
    try:

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = GMAIL_USER
        msg["To"]      = MD_EMAIL

        full_html = f"""<html><body style="font-family:Arial,sans-serif;max-width:700px;margin:0 auto;background:#f5f5f5;padding:20px">
          <div style="background:linear-gradient(135deg,#1B5E20,#2E7D32);padding:20px 25px;border-radius:10px 10px 0 0">
            <h2 style="color:white;margin:0;font-size:20px">Permaweld AI — Evening Report</h2>
            <p style="color:#A5D6A7;margin:3px 0;font-size:12px">{NOW}</p>
          </div>
          <div style="background:white;padding:20px 25px;border:1px solid #e0e0e0;border-top:none;border-radius:0 0 10px 10px">
            {html_body}
          </div>
          <p style="color:#999;font-size:11px;text-align:center;margin-top:10px">
            Permaweld AI | Auto Evening Summary | Do not reply
          </p>
        </body></html>"""

        msg.attach(MIMEText(full_html, "html"))
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(GMAIL_USER, GMAIL_PASSWORD)
            server.sendmail(GMAIL_USER, MD_EMAIL, msg.as_string())
        log(f"Email sent: {subject}")
        return True
    except Exception as e:
        log(f"Email error: {e}")
        return False


# ── Main ──────────────────────────────────────────────────────────────────────

def run():
    log("=" * 50)
    log("PERMAWELD EVENING SUMMARY — Starting...")
    log("=" * 50)

    wa_text, html_body, stats = build_summary()

    log(f"Stats: Sales Rs {stats['sale_total']:,.0f} | Invoices: {stats['invoices']} | OOS: {stats['oos']} | Outstanding: {stats['out_count']}")

    email_ok = send_email(html_body, stats)
    wa_ok    = send_whatsapp(wa_text)

    log(f"Done! Email: {'sent' if email_ok else 'failed'} | WhatsApp: {'sent' if wa_ok else 'skipped/failed'}")
    return email_ok or wa_ok


if __name__ == "__main__":
    run()
