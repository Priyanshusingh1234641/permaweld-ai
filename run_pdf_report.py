"""
Permaweld Auto PDF Report
Runs daily via Windows Task Scheduler
Generates a Stock+Billing PDF and sends a text summary via WhatsApp +
the PDF via email (both real-send paths — see agent_core/notifications/
live_send_gate.py; disabled unless LIVE_SEND_ENABLED=true).

Real safety fix, 2026-11-10 (owner's explicit instruction): this
docstring previously said "uploads to file.io" — that capability (also
0x0.st and gofile.io, all public anonymous third-party hosts) has been
removed from utils/whatsapp_sender.py entirely; this script's own
WhatsApp send (send_whatsapp_report() below) never called the
upload-and-share-a-link path to begin with (it sends a plain text
summary only), so this correction is to the docstring's own stale
claim, not a behavior change here.
"""
import sys
sys.path.insert(0, r'C:\Users\rajpu\Desktop\permaweld_ai')
sys.stdout.reconfigure(encoding='utf-8', errors='replace') if hasattr(sys.stdout, 'reconfigure') else None

import os
import requests
from datetime import datetime
from dotenv import load_dotenv

load_dotenv(r'C:\Users\rajpu\Desktop\permaweld_ai\.env')

LOG_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\logs\pdf_report_log.txt"
os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)

NOW = datetime.now().strftime("%d %b %Y  |  %I:%M %p")


def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def generate_pdf():
    log("Generating PDF report...")
    try:
        from utils.pdf_generator import PermaweldPDFGenerator
        path = PermaweldPDFGenerator().generate_stock_report()
        log(f"PDF generated: {path}")
        return path
    except Exception as e:
        log(f"PDF generation failed: {e}")
        return None


def send_whatsapp_report(pdf_path):
    log("Building report and sending via WhatsApp...")
    try:
        from utils.whatsapp_sender import send_whatsapp as _wa, get_setup_status
        if not get_setup_status()["any_configured"]:
            log("WhatsApp not configured.")
            return False

        lines = [
            "━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "*PERMAWELD PVT. LTD.*",
            "📄 Daily Stock & Billing Report",
            f"_{NOW}_",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━",
        ]

        # Stock
        try:
            from utils.stock_loader import load_stock_data
            sdf = load_stock_data()
            if not sdf.empty and "stock_status" in sdf.columns:
                oos = sdf[sdf["stock_status"] == "out_of_stock"]
                low = sdf[sdf["stock_status"] == "low_stock"]
                nc  = "product_name" if "product_name" in sdf.columns else sdf.columns[0]
                lines.append(f"\n❌ *OUT OF STOCK — {len(oos)} items*")
                for _, r in oos.iterrows():
                    cat = str(r.get("category",""))
                    bal = float(r.get("current_stock", r.get("balance", 0)) or 0)
                    lines.append(f"  ▪ {str(r[nc])[:32]} ({cat}) — Bal:{bal:.0f}")
                lines.append(f"\n⚠️ *LOW STOCK — {len(low)} items*")
                for _, r in low.iterrows():
                    cat = str(r.get("category",""))
                    bal = float(r.get("current_stock", r.get("balance", 0)) or 0)
                    lines.append(f"  ▪ {str(r[nc])[:32]} ({cat}) — Bal:{bal:.0f}")
        except Exception as e:
            log(f"Stock load error: {e}")
            lines.append("\n📦 Stock data unavailable.")

        # Outstanding
        try:
            from smart_accounts import load_outstanding
            odf = load_outstanding()
            if not odf.empty and "pending_amount" in odf.columns:
                total = float(pd.to_numeric(odf["pending_amount"], errors="coerce").sum())
                lines.append(f"\n💳 *Outstanding: Rs {total:,.0f}*")
                if "payment_status" in odf.columns:
                    ov = odf[odf["payment_status"] == "overdue"]
                    if not ov.empty:
                        lines.append(f"  🚨 Overdue: {len(ov)} parties")
                        amt_col = "pending_amount"
                        for _, r in ov.nlargest(5, amt_col).iterrows():
                            nm = r.get("customer_name", r.get("party_name","?"))
                            am = float(r.get(amt_col, 0))
                            lines.append(f"  ▪ {str(nm)[:28]}: Rs {am:,.0f}")
        except Exception as e:
            log(f"Outstanding load error: {e}")

        lines += [
            "",
            f"📄 PDF saved: {os.path.basename(pdf_path)}",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "_Permaweld AI Dashboard_",
        ]

        result = _wa("\n".join(lines))
        if result["success"]:
            log(f"WhatsApp sent via {result.get('provider','')}")
            return True
        else:
            log(f"WhatsApp failed: {result['message']}")
            return False
    except Exception as e:
        log(f"WhatsApp error: {e}")
        return False


def send_email_report(pdf_path):
    log("Sending PDF via Email...")
    try:
        from report_sender import send_email_with_pdf
        email_to = os.getenv("ALERT_TO_EMAIL", os.getenv("REPORT_EMAIL_TO",""))
        if not email_to:
            log("ALERT_TO_EMAIL not set in .env — skipping email.")
            return False
        subject   = f"Permaweld — Stock & Billing Report | {datetime.now().strftime('%d %b %Y')}"
        body_html = f"""
        <div style="font-family:Arial,sans-serif">
          <div style="background:linear-gradient(135deg,#1B5E20,#2E7D32);padding:20px;border-radius:10px 10px 0 0">
            <h2 style="color:white;margin:0">📄 Permaweld Daily Report</h2>
            <p style="color:#A5D6A7;margin:5px 0 0">{datetime.now().strftime('%d %b %Y  |  %I:%M %p')}</p>
          </div>
          <div style="background:#fff;padding:20px;border:1px solid #e0e0e0;border-radius:0 0 10px 10px">
            <p>Please find the attached Stock & Billing PDF report.</p>
            <ul>
              <li>📦 Full Stock Status (Out of Stock, Low Stock)</li>
              <li>🚚 Dispatch Log</li>
              <li>💰 Billing & OD Status</li>
            </ul>
            <p style="color:#888;font-size:12px">Auto-generated by Permaweld AI Dashboard</p>
          </div>
        </div>"""
        ok = send_email_with_pdf(to_emails=[email_to], subject=subject, body_html=body_html, pdf_path=pdf_path)
        if ok:
            log(f"Email sent to {email_to}")
        else:
            log("Email sending failed")
        return ok
    except Exception as e:
        log(f"Email error: {e}")
        return False


def run():
    log("=" * 50)
    log("PERMAWELD AUTO PDF REPORT — Starting...")
    log("=" * 50)

    pdf_path = generate_pdf()
    if not pdf_path:
        log("Aborting — PDF generation failed.")
        return False

    email_ok = send_email_report(pdf_path)
    wa_ok    = send_whatsapp_report(pdf_path)

    log(f"Done! PDF: {os.path.basename(pdf_path)} | Email: {'sent' if email_ok else 'failed'} | WhatsApp: {'sent' if wa_ok else 'failed'}")
    return email_ok or wa_ok


if __name__ == "__main__":
    run()
