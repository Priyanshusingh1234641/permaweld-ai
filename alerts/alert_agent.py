"""
Permaweld Alert Agent — Email Alerts via Gmail
Real Excel data — no database needed
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')
sys.stdout.reconfigure(encoding='utf-8', errors='replace') if hasattr(sys.stdout, 'reconfigure') else None

import smtplib
import pandas as pd
from email.mime.text      import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime             import datetime, timedelta
import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except: pass

GMAIL_USER     = os.getenv("GMAIL_USER", "")
GMAIL_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
ALERT_TO_EMAIL = os.getenv("ALERT_TO_EMAIL", "")

SALES_FILE       = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk1_sales\sales_data.xlsx"
BILLING_FILE     = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk3_accounts\billing_data.xlsx"
TENDER_FILE      = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk2_tender\tender_data.xlsx"
OUTSTANDING_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk3_accounts\outstanding_data.xlsx"
STOCK_FILE       = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock\stock_data.xlsx"


def _safe_list(x):
    """Convert int/list/None to list safely"""
    if x is None:              return []
    if isinstance(x, int):    return [{"count": x}] if x > 0 else []
    if isinstance(x, list):   return x
    return []


def _safe_len(x):
    """Get length safely — handles int, list, None"""
    if x is None:            return 0
    if isinstance(x, int):  return x
    try:                     return len(x)
    except:                  return 0


class AlertAgent:
    def __init__(self):
        self.alerts_sent = []

    def _load_billing(self):
        try:
            from smart_accounts import load_all_billing
            return load_all_billing()
        except: pass
        try:
            from utils.billing_loader import load_billing
            return load_billing()
        except:
            return pd.DataFrame()

    def _load_outstanding(self):
        try:
            from smart_accounts import load_outstanding
            df = load_outstanding()
            if not df.empty:
                df = df.loc[:, ~df.columns.duplicated()].reset_index(drop=True)
            return df
        except: pass
        try:
            from utils.outstanding_loader import load_outstanding
            data = load_outstanding()
            df = data.get("sheet1", pd.DataFrame())
            if not df.empty:
                df = df.loc[:, ~df.columns.duplicated()].reset_index(drop=True)
            return df
        except:
            return pd.DataFrame()

    def _load_tender(self):
        try:
            from utils.tender_loader import load_tender_data
            td = load_tender_data()
            frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
            return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
        except:
            return pd.DataFrame()

    def _load_stock(self):
        try:
            from utils.stock_loader import get_stock_summary
            return get_stock_summary()
        except:
            return {}

    def send_email(self, subject: str, body: str, to_email: str = None) -> bool:
        # Real incident, 2026-11-10 — see agent_core/notifications/
        # live_send_gate.py's own docstring for the full story. This is
        # the ONE AlertAgent.send_email() implementation, reused by
        # health_monitor.py (every 5 minutes) and agent_core/alerts/
        # alert_lifecycle_service.py's hourly observer — gating it here
        # covers both automatically.
        from agent_core.notifications.live_send_gate import is_live_send_enabled

        to = to_email or ALERT_TO_EMAIL or GMAIL_USER
        if not is_live_send_enabled():
            print(f"blocked: live send disabled. Alert: {subject}")
            try:
                from agent_core.notifications.test_mode_outbox import send_test_mode

                send_test_mode(channel="email", to=[to] if to else [], subject=subject, body=body, source="alert_agent", reason="blocked: live send disabled")
            except Exception:  # noqa: BLE001 — a blocked send must never itself raise
                pass
            self.alerts_sent.append({"subject": subject, "time": str(datetime.now()), "sent": False, "blocked": "live_send_disabled"})
            return False

        from agent_core.notifications.live_send_gate import is_recipient_allowed

        if not is_recipient_allowed(to):
            print(f"blocked: not in allowlist. Alert: {subject}")
            try:
                from agent_core.notifications.test_mode_outbox import send_test_mode

                send_test_mode(channel="email", to=[to] if to else [], subject=subject, body=body, source="alert_agent", reason="blocked: not in allowlist")
            except Exception:  # noqa: BLE001
                pass
            self.alerts_sent.append({"subject": subject, "time": str(datetime.now()), "sent": False, "blocked": "not_in_allowlist"})
            return False

        if not GMAIL_USER or not GMAIL_PASSWORD:
            print(f"⚠️ Email not configured. Alert: {subject}")
            self.alerts_sent.append({"subject": subject, "time": str(datetime.now()), "sent": False})
            return False
        try:
            to  = to_email or ALERT_TO_EMAIL or GMAIL_USER
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"]    = GMAIL_USER
            msg["To"]      = to

            html = f"""
            <html><body style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto">
            <div style="background:#1B5E20;padding:20px;border-radius:8px 8px 0 0">
              <h2 style="color:white;margin:0">Permaweld AI Alert</h2>
              <p style="color:#A5D6A7;margin:4px 0">{datetime.now().strftime('%d %B %Y, %I:%M %p')}</p>
            </div>
            <div style="background:#f8f9fa;padding:20px;border-radius:0 0 8px 8px;border:1px solid #dee2e6">
              {body}
            </div>
            <p style="color:#999;font-size:12px;text-align:center;margin-top:10px">
              Permaweld AI System | Automated Alert
            </p>
            </body></html>
            """
            msg.attach(MIMEText(html, "html"))

            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
                server.login(GMAIL_USER, GMAIL_PASSWORD)
                server.sendmail(GMAIL_USER, to, msg.as_string())

            print(f"✅ Email sent: {subject}")
            self.alerts_sent.append({"subject": subject, "time": str(datetime.now()), "sent": True})
            return True

        except Exception as e:
            print(f"❌ Email error: {e}")
            self.alerts_sent.append({"subject": subject, "time": str(datetime.now()), "sent": False, "error": str(e)})
            return False

    def check_payment_overdue(self) -> bool:
        billing = self._load_billing()
        if billing.empty:
            return False

        if "payment_status" in billing.columns:
            overdue = billing[billing["payment_status"].astype(str).str.lower().isin(
                ["pending", "overdue"]
            )]
        else:
            overdue = pd.DataFrame()

        if overdue.empty:
            return False

        total_overdue = 0
        if "outstanding_amount" in overdue.columns:
            total_overdue = pd.to_numeric(overdue["outstanding_amount"], errors="coerce").sum()
        elif "amount" in overdue.columns:
            total_overdue = pd.to_numeric(overdue["amount"], errors="coerce").sum()

        rows = ""
        if "client_name" in overdue.columns:
            amt_col = "outstanding_amount" if "outstanding_amount" in overdue.columns else "amount"
            if amt_col in overdue.columns:
                top = overdue.groupby("client_name")[amt_col].sum().nlargest(10)
                for client, amt in top.items():
                    rows += f"<tr><td style='padding:8px'>{client}</td><td style='padding:8px;color:#E53935'><b>Rs {float(amt):,.0f}</b></td><td style='padding:8px'>Pending</td></tr>"

        body = f"""
        <div style="background:#FFEBEE;border-left:4px solid #E53935;padding:15px;border-radius:5px;margin-bottom:15px">
          <h3 style="color:#E53935;margin:0">Payment Pending Alert</h3>
          <p>{len(overdue)} invoice(s) pending | Total: Rs {total_overdue:,.0f}</p>
        </div>
        <table style="width:100%;border-collapse:collapse;border:1px solid #dee2e6">
          <thead style="background:#1B5E20;color:white">
            <tr><th style="padding:10px">Client</th><th style="padding:10px">Outstanding</th><th style="padding:10px">Status</th></tr>
          </thead>
          <tbody>{rows}</tbody>
        </table>
        <p style="margin-top:10px"><b>Action:</b> Follow up with clients for payment.</p>
        """
        return self.send_email(
            subject=f"Payment Pending: {len(overdue)} Invoices — Rs {total_overdue/100000:.1f}L",
            body=body
        )

    def check_outstanding_critical(self) -> bool:
        out_df = self._load_outstanding()
        if out_df.empty:
            return False

        critical = pd.DataFrame()
        if "days_360_plus" in out_df.columns:
            critical = out_df[pd.to_numeric(out_df["days_360_plus"], errors="coerce").fillna(0) > 0]
        elif "aging_category" in out_df.columns:
            critical = out_df[out_df["aging_category"].str.contains("Critical", na=False)]

        if critical.empty:
            return False

        total_critical = pd.to_numeric(
            critical.get("pending_amount", critical.get("total_outstanding", pd.Series())),
            errors="coerce"
        ).sum()

        rows = ""
        if "client_name" in critical.columns:
            for _, row in critical.iterrows():
                client  = row.get("client_name", "")
                amt     = row.get("pending_amount", row.get("total_outstanding", 0))
                over360 = row.get("days_360_plus", 0)
                rows += f"<tr><td style='padding:8px'>{client}</td><td style='padding:8px;color:#E53935'><b>Rs {float(amt):,.0f}</b></td><td style='padding:8px;color:#B71C1C'><b>Rs {float(over360):,.0f}</b></td></tr>"

        body = f"""
        <div style="background:#FFEBEE;border-left:4px solid #B71C1C;padding:15px;border-radius:5px;margin-bottom:15px">
          <h3 style="color:#B71C1C;margin:0">CRITICAL: Outstanding 360+ Days</h3>
          <p>{len(critical)} client(s) with critical outstanding!</p>
        </div>
        <table style="width:100%;border-collapse:collapse;border:1px solid #dee2e6">
          <thead style="background:#B71C1C;color:white">
            <tr><th style="padding:10px">Client</th><th style="padding:10px">Total Outstanding</th><th style="padding:10px">360+ Days</th></tr>
          </thead>
          <tbody>{rows}</tbody>
        </table>
        <p style="margin-top:10px"><b>Immediate Action:</b> Legal notice / senior follow-up required.</p>
        """
        return self.send_email(
            subject=f"CRITICAL Outstanding: {len(critical)} Clients — 360+ Days Pending",
            body=body
        )

    def check_tender_deadlines(self, days_ahead: int = 7) -> bool:
        tender_df = self._load_tender()
        if tender_df.empty:
            return False

        if "po_status" in tender_df.columns:
            pending = tender_df[~tender_df["po_status"].astype(str).str.lower().str.contains(
                "order received|received|po received", na=False
            )]
        else:
            pending = tender_df

        if pending.empty:
            return False

        rows = ""
        count = 0
        for _, row in pending.head(15).iterrows():
            client = row.get("client_name", "")
            status = row.get("po_status", "Pending")
            value  = row.get("tender_value", 0)
            if pd.isna(client) or str(client).strip() == "":
                continue
            rows += f"<tr><td style='padding:8px'>{client}</td><td style='padding:8px'>Rs {float(value or 0):,.0f}</td><td style='padding:8px'>{status}</td></tr>"
            count += 1

        if count == 0:
            return False

        body = f"""
        <div style="background:#FFF8E1;border-left:4px solid #FFB300;padding:15px;border-radius:5px;margin-bottom:15px">
          <h3 style="color:#E65100;margin:0">Tender PO Pending Alert</h3>
          <p>{count} tender(s) awaiting PO!</p>
        </div>
        <table style="width:100%;border-collapse:collapse;border:1px solid #dee2e6">
          <thead style="background:#1B5E20;color:white">
            <tr><th style="padding:10px">Client</th><th style="padding:10px">Tender Value</th><th style="padding:10px">PO Status</th></tr>
          </thead>
          <tbody>{rows}</tbody>
        </table>
        <p style="margin-top:10px"><b>Action:</b> Follow up with clients for PO confirmation.</p>
        """
        return self.send_email(
            subject=f"Tender PO Pending: {count} Tenders Awaiting Confirmation",
            body=body
        )

    def check_stock(self) -> bool:
        LOW_THRESH = 10
        df_stock = pd.DataFrame()
        df_disp  = pd.DataFrame()
        try:
            from utils.stock_loader import load_stock_data, get_dispatch_df
            df_stock = load_stock_data()
            df_disp  = get_dispatch_df()
        except: pass

        oos_count = low_count = in_stock_count = 0
        stock_rows = ""
        TD = "padding:8px;border-bottom:1px solid #f0f0f0"

        if not df_stock.empty and "current_stock" in df_stock.columns:
            cs      = pd.to_numeric(df_stock["current_stock"], errors="coerce").fillna(0)
            oos_df  = df_stock[cs <= 0]
            low_df  = df_stock[(cs > 0) & (cs <= LOW_THRESH)]
            oos_count      = len(oos_df)
            low_count      = len(low_df)
            in_stock_count = int((cs > LOW_THRESH).sum())

            for _, row in oos_df.iterrows():
                prod  = row.get("product_name","")
                cat   = row.get("category","")
                pack  = row.get("pack","") or row.get("grade","") or "-"
                qty_in= float(row.get("qty_in",0) or 0)
                disp  = float(row.get("dispatched",0) or 0)
                bal   = float(row.get("current_stock",0) or 0)
                stock_rows += f"<tr style='background:#FFEBEE'><td style='{TD}'><b>{prod}</b></td><td style='{TD}'>{cat}</td><td style='{TD}'>{pack}</td><td style='{TD};text-align:right'>{qty_in:,.0f}</td><td style='{TD};text-align:right'>{disp:,.0f}</td><td style='{TD};text-align:right;color:#C62828;font-weight:bold'>{bal:,.1f}</td><td style='{TD}'><span style='background:#C62828;color:white;padding:2px 8px;border-radius:10px;font-size:11px'>OUT OF STOCK</span></td></tr>"

            for _, row in low_df.iterrows():
                prod  = row.get("product_name","")
                cat   = row.get("category","")
                pack  = row.get("pack","") or row.get("grade","") or "-"
                qty_in= float(row.get("qty_in",0) or 0)
                disp  = float(row.get("dispatched",0) or 0)
                bal   = float(row.get("current_stock",0) or 0)
                stock_rows += f"<tr style='background:#FFF8E1'><td style='{TD}'><b>{prod}</b></td><td style='{TD}'>{cat}</td><td style='{TD}'>{pack}</td><td style='{TD};text-align:right'>{qty_in:,.0f}</td><td style='{TD};text-align:right'>{disp:,.0f}</td><td style='{TD};text-align:right;color:#E65100;font-weight:bold'>{bal:,.1f}</td><td style='{TD}'><span style='background:#FFB300;color:white;padding:2px 8px;border-radius:10px;font-size:11px'>LOW STOCK</span></td></tr>"
        else:
            ss = self._load_stock()
            oos_count = _safe_len(ss.get("out_of_stock", 0))
            low_count = _safe_len(ss.get("low_stock", 0))

        if not oos_count and not low_count:
            return False

        # Recent dispatches
        disp_rows = ""
        if not df_disp.empty:
            date_col = next((c for c in ["inv_date","dkt_date","delivery_date"] if c in df_disp.columns), None)
            for _, row in df_disp.tail(10).iterrows():
                date = str(row.get(date_col,"") if date_col else "").split(" ")[0]
                disp_rows += f"<tr><td style='{TD}'>{date}</td><td style='{TD}'>{row.get('customer','')}</td><td style='{TD}'>{row.get('product','')}</td><td style='{TD};text-align:right'>{float(row.get('qty',0) or 0):,.0f}</td><td style='{TD}'>{row.get('delivery_place','')}</td></tr>"

        stock_table = f"""
        <table style="width:100%;border-collapse:collapse;font-size:12px;margin-bottom:10px">
          <tr style="background:#1B5E20;color:white">
            <th style="padding:8px;text-align:left">Product</th><th style="padding:8px;text-align:left">Category</th>
            <th style="padding:8px;text-align:left">Pack/Grade</th><th style="padding:8px;text-align:right">Stock In</th>
            <th style="padding:8px;text-align:right">Dispatched</th><th style="padding:8px;text-align:right">Balance</th>
            <th style="padding:8px;text-align:left">Status</th>
          </tr>{stock_rows}
        </table>""" if stock_rows else "<p style='color:#2E7D32'>All products in stock.</p>"

        disp_table = f"""
        <p style="margin:12px 0 6px;font-weight:bold;color:#1B5E20">Recent Dispatches</p>
        <table style="width:100%;border-collapse:collapse;font-size:12px">
          <tr style="background:#37474F;color:white">
            <th style="padding:7px;text-align:left">Date</th><th style="padding:7px;text-align:left">Customer</th>
            <th style="padding:7px;text-align:left">Product</th><th style="padding:7px;text-align:right">Qty</th>
            <th style="padding:7px;text-align:left">Place</th>
          </tr>{disp_rows}
        </table>""" if disp_rows else ""

        body = f"""
        <div style="background:#FFEBEE;border-left:4px solid #E53935;padding:15px;border-radius:5px;margin-bottom:15px">
          <h3 style="color:#E53935;margin:0">Stock Status Report</h3>
          <div style="display:flex;gap:15px;margin-top:8px;flex-wrap:wrap">
            <span style="background:#C62828;color:white;padding:3px 10px;border-radius:10px;font-size:12px">OUT OF STOCK: {oos_count}</span>
            <span style="background:#FFB300;color:white;padding:3px 10px;border-radius:10px;font-size:12px">LOW STOCK: {low_count}</span>
            <span style="background:#2E7D32;color:white;padding:3px 10px;border-radius:10px;font-size:12px">IN STOCK: {in_stock_count}</span>
          </div>
        </div>
        {stock_table}
        {disp_table}
        <p style="margin-top:12px"><b>Action:</b> Arrange immediate reorder for out-of-stock items.</p>
        """
        return self.send_email(
            subject=f"Stock Alert: {oos_count} Out of Stock | {low_count} Low Stock | {in_stock_count} OK",
            body=body
        )

    def run_all_checks(self):
        print("\n" + "="*50)
        print("PERMAWELD ALERT AGENT — Running all checks...")
        print("="*50)
        self.check_payment_overdue()
        self.check_outstanding_critical()
        self.check_tender_deadlines()
        self.check_stock()
        print(f"\nDone! {len(self.alerts_sent)} alert(s) sent.")
        return self.alerts_sent


if __name__ == "__main__":
    agent = AlertAgent()
    agent.run_all_checks()