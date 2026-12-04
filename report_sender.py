"""
Permaweld Report Sender
- Email:     PDF attachment via Gmail SMTP
- WhatsApp:  Twilio Sandbox (primary) → CallMeBot (fallback)
"""
import os, io, smtplib, ssl, urllib.request, urllib.parse
from email.mime.multipart import MIMEMultipart
from email.mime.text      import MIMEText
from email.mime.base      import MIMEBase
from email.encoders       import encode_base64
from email.utils          import formatdate, make_msgid
from datetime             import datetime
from dotenv               import load_dotenv

load_dotenv()

GMAIL_USER = os.getenv("GMAIL_USER", "")
GMAIL_PASS = os.getenv("GMAIL_APP_PASSWORD", "")


def _mask_email(addr: str) -> str:
    """Owner request, 2026-11-20 — debug output must never print a real
    address. local[:3] + '***@' + domain, same masking style used
    throughout this session's own reporting."""
    if not addr or "@" not in addr:
        return "***"
    local, _, domain = addr.partition("@")
    return (local[:3] if len(local) >= 3 else local) + "***@" + domain


def _validate_pdf_bytes(data: bytes) -> tuple[bool, str]:
    """Owner request, 2026-11-20 — "check it is a real, non-empty, valid
    file BEFORE attaching." Three checks, in order:
      1. non-empty
      2. starts with the real PDF magic bytes (%PDF-) — rules out an
         HTML/text file that was merely saved with a .pdf name
      3. actually opens with pypdf and has at least one page — rules
         out a truncated/corrupt file that only LOOKS like a PDF from
         its header
    Returns (is_valid, reason) — reason is only meaningful when False."""
    if not data:
        return False, "empty (0 bytes)"
    if not data.lstrip(b"\x00\t\n\r ")[:5].startswith(b"%PDF-"):
        return False, "does not start with the PDF magic bytes (%PDF-) — likely HTML/text saved with a .pdf name, or corrupted"
    try:
        from pypdf import PdfReader

        page_count = len(PdfReader(io.BytesIO(data)).pages)
    except Exception as e:  # noqa: BLE001 — any parse failure means "not a real, openable PDF"
        return False, f"pypdf could not open it: {type(e).__name__}: {e}"
    if page_count < 1:
        return False, "opened but has 0 pages"
    return True, ""


def _sendmail_with_full_response(server: "smtplib.SMTP", from_addr: str, to_addrs: list, msg_string: str):
    """Real bug fix, 2026-11-20 — smtplib.SMTP.sendmail() computes the
    final DATA command's own (code, reply_text) internally (e.g. Gmail's
    "250 2.0.0 OK  <ts> <id> - gsmtp", which embeds Gmail's own queue
    id) but DISCARDS it — it only ever returns the dict of REFUSED
    recipients, never the accepting server's own reply. This is a
    line-for-line reimplementation of sendmail()'s own transaction
    (same SMTPSenderRefused/SMTPRecipientsRefused/SMTPDataError
    exceptions, on the exact same conditions — the error-handling
    contract callers already depend on is unchanged), with one
    addition: the DATA command's real (code, text) is returned instead
    of thrown away, so a caller can show the actual SMTP conversation
    result rather than just "no exception was raised."
    Returns (refused_recipients_dict, data_reply_code, data_reply_text).
    """
    server.ehlo_or_helo_if_needed()
    (code, resp) = server.mail(from_addr)
    if code != 250:
        if code == 421:
            server.close()
        else:
            server._rset()
        raise smtplib.SMTPSenderRefused(code, resp, from_addr)
    refused: dict = {}
    for addr in to_addrs:
        (code, resp) = server.rcpt(addr)
        if code not in (250, 251):
            refused[addr] = (code, resp)
        if code == 421:
            server.close()
            raise smtplib.SMTPRecipientsRefused(refused)
    if len(refused) == len(to_addrs):
        # every recipient refused — nothing was sent
        server._rset()
        raise smtplib.SMTPRecipientsRefused(refused)
    (data_code, data_resp) = server.data(msg_string)
    if data_code != 250:
        if data_code == 421:
            server.close()
        else:
            server._rset()
        raise smtplib.SMTPDataError(data_code, data_resp)
    data_text = data_resp.decode("utf-8", errors="replace") if isinstance(data_resp, bytes) else data_resp
    return refused, data_code, data_text

TWILIO_SID   = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM  = os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")
WHATSAPP_TO  = os.getenv("WHATSAPP_TO", "")


# ════════════════════════════════════════════════════
# EMAIL — Gmail SMTP with PDF attachment
# ════════════════════════════════════════════════════
def send_email_with_pdf(
    to_emails: list,
    subject:   str,
    body_text: str,
    pdf_bytes: bytes,
    pdf_filename: str = "report.pdf",
    body_html: str = "",
    from_name: str = "Permaweld Reports",
    *,
    allow_login_code_recipients: bool = False,
) -> dict:
    """
    Send email with PDF attachment via Gmail SMTP.
    Returns {"success": bool, "message": str}

    `allow_login_code_recipients` (owner request, 2026-12-04, OTP Stage 2
    prep) — keyword-only, defaults False. True checks the recipient
    against the UNION of LIVE_SEND_ALLOWED_RECIPIENTS and the narrower
    LOGIN_CODE_ALLOWED_RECIPIENTS; False (every existing caller, unchanged)
    checks only the general allowlist. There is deliberately NO way to
    set this from an HTTP request body anywhere in this app — only
    fastapi_service/routers/notifications.py's dedicated POST
    /send-login-code route passes True, hardcoded, never from caller
    input. Every other sender (daily report, critical alerts, manual
    stock report, the general POST /send-email route) always leaves this
    False, so widening LOGIN_CODE_ALLOWED_RECIPIENTS can only ever widen
    who receives a login code — never any other automated email.
    """
    # Real incident, 2026-11-10 — see agent_core/notifications/
    # live_send_gate.py's own docstring.
    from agent_core.notifications.live_send_gate import is_live_send_enabled

    if not is_live_send_enabled():
        try:
            from agent_core.notifications.test_mode_outbox import send_test_mode

            send_test_mode(channel="email", to=to_emails, subject=subject, body=body_html or body_text, source="report_sender", attachment_name=pdf_filename, reason="blocked: live send disabled")
        except Exception:  # noqa: BLE001 — a blocked send must never itself raise
            pass
        return {"success": False, "message": "blocked: live send disabled"}

    # Owner request, 2026-11-20 — recipient allowlist. Sends only to the
    # allowed subset; the rest are recorded to the outbox instead of
    # silently dropped, never an all-or-nothing block.
    from agent_core.notifications.live_send_gate import filter_allowed_recipients, filter_allowed_recipients_for_login_code

    filter_fn = filter_allowed_recipients_for_login_code if allow_login_code_recipients else filter_allowed_recipients
    allowed_emails, blocked_emails = filter_fn(to_emails)
    if blocked_emails:
        try:
            from agent_core.notifications.test_mode_outbox import send_test_mode

            send_test_mode(channel="email", to=blocked_emails, subject=subject, body=body_html or body_text, source="report_sender", attachment_name=pdf_filename, reason="blocked: not in allowlist")
        except Exception:  # noqa: BLE001
            pass
    if not allowed_emails:
        return {"success": False, "message": "blocked: not in allowlist"}
    to_emails = allowed_emails

    if not GMAIL_USER or not GMAIL_PASS:
        return {"success": False, "message": "GMAIL_USER or GMAIL_APP_PASSWORD not set in .env"}

    try:
        msg = MIMEMultipart("mixed")
        msg["From"]    = f"{from_name} <{GMAIL_USER}>"
        msg["To"]      = ", ".join(to_emails)
        msg["Subject"] = subject
        # Real bug fix, 2026-11-20 — this message had NO Date or
        # Message-ID header at all. Both are near-universal spam-filter
        # signals (a legitimate MTA always sets them); a receiving
        # mailbox is far more likely to silently route a header-missing
        # message to Spam than to bounce it, which is consistent with
        # "SMTP said success, but it never showed up in the inbox."
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain=(GMAIL_USER.split("@")[-1] if "@" in GMAIL_USER else None))

        # Body
        alt = MIMEMultipart("alternative")
        alt.attach(MIMEText(body_text, "plain"))
        if body_html:
            alt.attach(MIMEText(body_html, "html"))
        else:
            # Auto-generate HTML from plain text
            html = f"""<html><body style="font-family:Arial,sans-serif;max-width:650px;margin:auto;">
            <div style="background:#1B5E20;padding:16px 20px;border-radius:8px 8px 0 0;">
              <h2 style="color:white;margin:0;font-size:18px;">Permaweld Pvt Ltd</h2>
              <p style="color:#A5D6A7;margin:4px 0 0;font-size:12px;">Automated Report</p>
            </div>
            <div style="padding:20px;border:1px solid #e0e0e0;border-top:none;border-radius:0 0 8px 8px;">
              <pre style="font-size:13px;line-height:1.6;white-space:pre-wrap;">{body_text}</pre>
              <hr style="border:none;border-top:1px solid #e0e0e0;margin:16px 0;">
              <p style="font-size:11px;color:#888;">
                This is an automated report from Permaweld AI Dashboard.<br>
                Generated: {datetime.now().strftime('%d-%b-%Y %H:%M')}
              </p>
            </div></body></html>"""
            alt.attach(MIMEText(html, "html"))
        msg.attach(alt)

        # PDF attachment — owner request, 2026-11-20: validate BEFORE
        # attaching, and skip the attachment entirely (never attach a
        # broken one) when it fails validation or no bytes were given
        # at all. Content-Type is now the real application/pdf — the
        # old code used the generic application/octet-stream
        # regardless of content, which combined with a 0-byte payload
        # on every /send-email call (that endpoint always passes
        # pdf_bytes=b"") produced a file Gmail could not open.
        attachment_included = False
        attachment_skip_reason: str | None = None
        if pdf_bytes:
            is_valid, reason = _validate_pdf_bytes(pdf_bytes)
            if is_valid:
                safe_filename = pdf_filename if pdf_filename.lower().endswith(".pdf") else f"{pdf_filename}.pdf"
                part = MIMEBase("application", "pdf")
                part.set_payload(pdf_bytes)
                encode_base64(part)
                part.add_header("Content-Disposition", "attachment", filename=safe_filename)
                msg.attach(part)
                attachment_included = True
            else:
                attachment_skip_reason = reason
        else:
            attachment_skip_reason = "no PDF bytes provided"

        # Send — see _sendmail_with_full_response()'s own docstring for
        # why this isn't a bare server.sendmail() call any more.
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as server:
            server.login(GMAIL_USER, GMAIL_PASS)
            refused, data_code, data_text = _sendmail_with_full_response(server, GMAIL_USER, to_emails, msg.as_string())

        # Real bug fix, 2026-11-20 — "success" must only be True when
        # SMTP actually accepted EVERY recipient, never just "no
        # exception happened to be raised." A partial refusal (some
        # recipients accepted, others not — the specific silent-failure
        # shape sendmail()'s own return value could reveal but the old
        # code never inspected) now correctly reports success=False.
        success = not refused
        message = (
            f"Email sent to {', '.join(to_emails)}" if success
            else f"SMTP refused {len(refused)}/{len(to_emails)} recipient(s): {list(refused.keys())}"
        )
        return {
            "success": success,
            "message": message,
            "smtp_host": "smtp.gmail.com",
            "smtp_port": 465,
            "from_masked": _mask_email(GMAIL_USER),
            "to_masked": [_mask_email(e) for e in to_emails],
            "message_id": msg["Message-ID"],
            "date_header": msg["Date"],
            "smtp_data_reply_code": data_code,
            "smtp_data_reply_text": data_text,
            "refused_recipients": {_mask_email(k): v for k, v in refused.items()},
            "attachment_included": attachment_included,
            "attachment_skip_reason": attachment_skip_reason,
        }

    except Exception as e:
        return {"success": False, "message": str(e)}


# ════════════════════════════════════════════════════
# WHATSAPP — CallMeBot free API (text messages)
# ════════════════════════════════════════════════════
def send_whatsapp(phone: str, message: str, apikey: str) -> dict:
    """
    Send WhatsApp text via CallMeBot free API.
    Setup: Send "I allow callmebot to send me messages" to +34 644 39 00 01 on WhatsApp.
    They reply with your API key.
    Returns {"success": bool, "message": str}
    """
    from agent_core.notifications.live_send_gate import is_live_send_enabled

    if not is_live_send_enabled():
        try:
            from agent_core.notifications.test_mode_outbox import send_test_mode

            send_test_mode(channel="whatsapp", to=[phone] if phone else [], subject=None, body=message, source="report_sender_callmebot", reason="blocked: live send disabled")
        except Exception:  # noqa: BLE001
            pass
        return {"success": False, "message": "blocked: live send disabled"}

    from agent_core.notifications.live_send_gate import is_recipient_allowed

    if not is_recipient_allowed(phone):
        try:
            from agent_core.notifications.test_mode_outbox import send_test_mode

            send_test_mode(channel="whatsapp", to=[phone] if phone else [], subject=None, body=message, source="report_sender_callmebot", reason="blocked: not in allowlist")
        except Exception:  # noqa: BLE001
            pass
        return {"success": False, "message": "blocked: not in allowlist"}

    if not phone or not apikey:
        return {"success": False, "message": "Phone or API key not set"}

    # Clean phone number
    phone = phone.strip().replace(" ", "").replace("-", "")
    if not phone.startswith("+"):
        phone = "+" + phone

    try:
        encoded_msg = urllib.parse.quote(message[:1500])  # CallMeBot 1500 char limit
        url = f"https://api.callmebot.com/whatsapp.php?phone={phone}&text={encoded_msg}&apikey={apikey}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20, encoding='utf-8') as resp:
            resp_text = resp.read().decode("utf-8", errors="ignore")
            if resp.status == 200 and ("message queued" in resp_text.lower() or "ok" in resp_text.lower()):
                return {"success": True, "message": f"WhatsApp sent to {phone}"}
            else:
                return {"success": False, "message": f"CallMeBot response: {resp_text[:200]}"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def send_whatsapp_to_multiple(phones_keys: list, message: str) -> list:
    results = []
    for phone, apikey in phones_keys:
        results.append({"phone": phone, **send_whatsapp(phone, message, apikey)})
    return results


# ════════════════════════════════════════════════════
# WHATSAPP — Twilio Sandbox (primary method)
# ════════════════════════════════════════════════════
def send_whatsapp_twilio(to_number: str, message: str) -> dict:
    """
    Send WhatsApp via Twilio Sandbox.
    to_number: just digits, e.g. "916307228576" (country code + number)
    """
    from agent_core.notifications.live_send_gate import is_live_send_enabled

    if not is_live_send_enabled():
        try:
            from agent_core.notifications.test_mode_outbox import send_test_mode

            send_test_mode(channel="whatsapp", to=[to_number] if to_number else [], subject=None, body=message, source="report_sender_twilio", reason="blocked: live send disabled")
        except Exception:  # noqa: BLE001
            pass
        return {"success": False, "message": "blocked: live send disabled"}

    from agent_core.notifications.live_send_gate import is_recipient_allowed

    if not is_recipient_allowed(to_number):
        try:
            from agent_core.notifications.test_mode_outbox import send_test_mode

            send_test_mode(channel="whatsapp", to=[to_number] if to_number else [], subject=None, body=message, source="report_sender_twilio", reason="blocked: not in allowlist")
        except Exception:  # noqa: BLE001
            pass
        return {"success": False, "message": "blocked: not in allowlist"}

    if not TWILIO_SID or not TWILIO_TOKEN:
        return {"success": False, "message": "Twilio credentials not set in .env"}

    try:
        from twilio.rest import Client
        client = Client(TWILIO_SID, TWILIO_TOKEN)

        # Format number
        to_num = to_number.strip().replace(" ", "").replace("-", "")
        if not to_num.startswith("+"):
            to_num = "+" + to_num

        msg = client.messages.create(
            from_=TWILIO_FROM,
            to=f"whatsapp:{to_num}",
            body=message[:1500]
        )
        return {"success": True, "message": f"Sent via Twilio (SID: {msg.sid[:16]}...)"}
    except Exception as e:
        return {"success": False, "message": f"Twilio error: {str(e)}"}


# ════════════════════════════════════════════════════
# STOCK REPORT — Build PDF + summary text
# ════════════════════════════════════════════════════
def generate_stock_pdf_and_summary(category: str = "All") -> tuple:
    """
    Build stock report PDF and WhatsApp summary text.
    Returns (pdf_bytes, summary_text, filename)
    """
    import pandas as pd
    from utils.stock_loader import load_stock_data, get_dispatch_df
    from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                    Table, TableStyle, PageBreak, Image as RLImage)
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT

    df = load_stock_data()
    disp_df = get_dispatch_df()
    today = datetime.now().strftime("%d-%b-%Y")
    now   = datetime.now().strftime("%Y%m%d_%H%M")

    if category != "All":
        df_r = df[df["category"] == category].copy()
    else:
        df_r = df.copy()

    cs = pd.to_numeric(df_r.get("current_stock", pd.Series(dtype=float)), errors="coerce").fillna(0)
    total_prods  = len(df_r)
    total_bal    = cs.sum()
    oos_count    = int((cs <= 0).sum())
    in_stk_count = int((cs > 0).sum())

    # ── WhatsApp / Email summary text ─────────────────────────
    lines = [
        f"📦 PERMAWELD STOCK REPORT — {today}",
        "─" * 36,
        f"Total Products : {total_prods}",
        f"In Stock       : {in_stk_count}",
        f"Out of Stock   : {oos_count}",
        f"Total Balance  : {total_bal:,.0f}",
        "",
        "📂 CATEGORY BREAKDOWN:",
    ]
    cat_order = ["OMEGA","CTRL","MAGNA","TLV","VELPLEX"]
    for cat in cat_order:
        cat_df = df_r[df_r["category"] == cat] if "category" in df_r.columns else pd.DataFrame()
        if cat_df.empty:
            continue
        cat_cs = pd.to_numeric(cat_df["current_stock"], errors="coerce").fillna(0)
        cat_oos = int((cat_cs <= 0).sum())
        lines.append(f"  {cat:8}: {cat_cs.sum():5.0f} bal | {len(cat_df)} prods"
                     + (f" | ⚠️{cat_oos} OOS" if cat_oos else ""))

    # OOS alert
    oos_df = df_r[cs <= 0]
    if not oos_df.empty:
        lines.append("")
        lines.append(f"❌ OUT OF STOCK ({len(oos_df)} products):")
        for _, r in oos_df.head(10).iterrows():
            lines.append(f"  • {r.get('product_name','')} [{r.get('category','')}]")
        if len(oos_df) > 10:
            lines.append(f"  ... and {len(oos_df)-10} more (see full PDF)")

    # Recent dispatch
    if not disp_df.empty:
        lines.append("")
        recent = disp_df.sort_values("inv_date", ascending=False).head(3) \
                 if "inv_date" in disp_df.columns else disp_df.head(3)
        lines.append(f"🚚 RECENT DISPATCHES:")
        for _, r in recent.iterrows():
            d = str(r.get("inv_date",""))[:10]
            lines.append(f"  {d} | {r.get('customer','')[:20]} | {r.get('product','')[:15]}")

    lines.append("")
    lines.append("📧 Full PDF report attached/emailed.")
    summary_text = "\n".join(lines)

    # ── PDF ────────────────────────────────────────────────────
    CAT_COLORS = {
        "OMEGA":   colors.HexColor("#2E7D32"),
        "CTRL":    colors.HexColor("#1565C0"),
        "MAGNA":   colors.HexColor("#E65100"),
        "TLV":     colors.HexColor("#6A1B9A"),
        "VELPLEX": colors.HexColor("#C62828"),
    }
    GREEN  = colors.HexColor("#1B5E20")
    LGREEN = colors.HexColor("#E8F5E9")
    GREY   = colors.HexColor("#F5F5F5")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                             rightMargin=12*mm, leftMargin=12*mm,
                             topMargin=12*mm, bottomMargin=12*mm)
    sty = getSampleStyleSheet()
    S  = ParagraphStyle("s",  parent=sty["Normal"], fontSize=8, leading=11)
    SB = ParagraphStyle("sb", parent=sty["Normal"], fontSize=8, leading=11,
                        fontName="Helvetica-Bold")
    T  = ParagraphStyle("t",  parent=sty["Normal"], fontSize=14, leading=18,
                        fontName="Helvetica-Bold")
    SM = ParagraphStyle("sm", parent=sty["Normal"], fontSize=10, leading=13,
                        fontName="Helvetica-Bold")

    def row_style(hdr_clr=GREEN):
        return TableStyle([
            ("BACKGROUND", (0,0), (-1,0),  hdr_clr),
            ("TEXTCOLOR",  (0,0), (-1,0),  colors.white),
            ("FONTNAME",   (0,0), (-1,0),  "Helvetica-Bold"),
            ("GRID",       (0,0), (-1,-1), 0.3, colors.grey),
            ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, GREY]),
            ("VALIGN",     (0,0), (-1,-1), "MIDDLE"),
            ("TOPPADDING",    (0,0), (-1,-1), 3),
            ("BOTTOMPADDING", (0,0), (-1,-1), 3),
        ])

    # ── Banner with Logo — same pattern as utils/pdf_generator.py's _header,
    # so every PDF this app produces (Reports page, Quotation, this WhatsApp/
    # Email stock report) carries the same Permaweld letterhead.
    LOGO_PATH = r"C:\Users\rajpu\Desktop\permaweld_ai\assets\permaweld_logo_pdf.png"
    try:
        if os.path.exists(LOGO_PATH):
            logo = RLImage(LOGO_PATH, width=18*mm, height=18*mm)
        else:
            logo = Paragraph("", ParagraphStyle("lg", fontSize=10, textColor=colors.white))
    except Exception:
        logo = Paragraph("", ParagraphStyle("lg", fontSize=10, textColor=colors.white))

    title_para = Paragraph(
        "PERMAWELD PVT LTD",
        ParagraphStyle("PWTitle2", fontSize=18, textColor=colors.white,
                       fontName="Helvetica-Bold", alignment=TA_CENTER))
    sub_para = Paragraph(
        f"Industrial Energy Solutions | 36+ Years of Excellence<br/><b>STOCK INTELLIGENCE REPORT</b>",
        ParagraphStyle("banner_sub", fontSize=9, textColor=colors.HexColor("#A5D6A7"), alignment=TA_RIGHT))

    banner = Table([[logo, title_para, sub_para]], colWidths=[22*mm, 90*mm, 68*mm])
    banner.setStyle(TableStyle([
        ("BACKGROUND",   (0,0), (-1,-1), GREEN),
        ("VALIGN",       (0,0), (-1,-1), "MIDDLE"),
        ("ALIGN",        (0,0), (0,0),   "CENTER"),
        ("ALIGN",        (1,0), (1,0),   "CENTER"),
        ("ALIGN",        (2,0), (2,0),   "RIGHT"),
        ("TOPPADDING",   (0,0), (-1,-1), 10),
        ("BOTTOMPADDING",(0,0), (-1,-1), 10),
        ("LEFTPADDING",  (0,0), (0,0),   8),
        ("RIGHTPADDING", (2,0), (2,0),   8),
    ]))

    elems = []
    elems.append(banner)
    elems.append(Spacer(1, 3*mm))
    elems.append(Paragraph(
        f"Generated: {datetime.now().strftime('%d-%b-%Y %H:%M')} | "
        f"Category: {category} | Total Products: {total_prods}",
        S))
    elems.append(Spacer(1, 4*mm))

    # KPI table
    kd = [[
        Paragraph("<b>Total Products</b>", S), Paragraph(f"<b>{total_prods}</b>", S),
        Paragraph("<b>In Stock</b>",        S), Paragraph(f"<b>{in_stk_count}</b>", S),
        Paragraph("<b>Out of Stock</b>",    S), Paragraph(f"<b>{oos_count}</b>", S),
        Paragraph("<b>Total Balance</b>",   S), Paragraph(f"<b>{total_bal:,.0f}</b>", S),
    ]]
    kt = Table(kd, colWidths=[30*mm,22*mm,22*mm,22*mm,28*mm,18*mm,28*mm,22*mm])
    kt.setStyle(TableStyle([
        ("BOX", (0,0), (-1,-1), 1, GREEN),
        ("GRID", (0,0), (-1,-1), 0.5, colors.HexColor("#A5D6A7")),
        ("BACKGROUND", (0,0), (-1,-1), LGREEN),
        ("TOPPADDING", (0,0), (-1,-1), 5),
        ("BOTTOMPADDING", (0,0), (-1,-1), 5),
    ]))
    elems.append(kt)
    elems.append(Spacer(1, 5*mm))

    # Per-category tables
    cats_to_show = [c for c in cat_order
                    if c in df_r["category"].values] if "category" in df_r.columns else [category]
    for cat in cats_to_show:
        cat_r = df_r[df_r["category"] == cat] if "category" in df_r.columns else df_r
        if cat_r.empty:
            continue
        cat_c = CAT_COLORS.get(cat, GREEN)
        cat_cs2 = pd.to_numeric(cat_r["current_stock"], errors="coerce").fillna(0)
        cat_oos2 = int((cat_cs2 <= 0).sum())
        elems.append(Paragraph(
            f"{cat} — {len(cat_r)} Products | Balance: {cat_cs2.sum():,.0f}"
            + (f" | ⚠️ {cat_oos2} Out of Stock" if cat_oos2 else ""),
            SM))
        elems.append(Spacer(1, 1*mm))
        hdr = [Paragraph(f"<b>{h}</b>", S)
               for h in ["Product","Sub-Category","Pack","Grade/Size","Qty In","Balance","Status"]]
        rows2 = [hdr]
        for _, r in cat_r.sort_values("current_stock", ascending=True).iterrows():
            stk = float(r.get("current_stock", 0) or 0)
            if stk <= 0:   st_t, st_c = "OUT", colors.HexColor("#DC2626")
            elif stk < 5:  st_t, st_c = "LOW", colors.HexColor("#D97706")
            else:           st_t, st_c = "OK",  colors.HexColor("#16A34A")
            sz = str(r.get("size", r.get("grade","")) or "")
            rows2.append([
                Paragraph(str(r.get("product_name",""))[:32], S),
                Paragraph(str(r.get("sub_category",""))[:20], S),
                Paragraph(str(r.get("pack",""))[:12], S),
                Paragraph(sz[:12], S),
                Paragraph(f'{float(r.get("qty_in",0) or 0):,.0f}', S),
                Paragraph(f"<b>{stk:,.0f}</b>", S),
                Paragraph(f"<b>{st_t}</b>",
                          ParagraphStyle("x", parent=sty["Normal"],
                                         fontSize=8, textColor=st_c)),
            ])
        tbl = Table(rows2, colWidths=[48*mm,28*mm,20*mm,20*mm,18*mm,18*mm,16*mm])
        tbl.setStyle(row_style(cat_c))
        elems.append(tbl)
        elems.append(Spacer(1, 5*mm))

    # Dispatch history
    if not disp_df.empty:
        elems.append(PageBreak())
        elems.append(Paragraph("DISPATCH HISTORY — Billing & Dispatch Sheet", T))
        elems.append(Spacer(1, 3*mm))
        dh_hdr = [Paragraph(f"<b>{h}</b>", S)
                  for h in ["Date","Inv. No.","Customer","Destination","Product","Qty","Courier"]]
        dh_rows = [dh_hdr]
        disp_s = (disp_df.sort_values("inv_date", ascending=False).head(150)
                  if "inv_date" in disp_df.columns else disp_df.head(150))
        for _, r in disp_s.iterrows():
            inv_d = str(r.get("inv_date",""))[:10] if str(r.get("inv_date","")) != "NaT" else ""
            dh_rows.append([
                Paragraph(inv_d, S),
                Paragraph(str(r.get("inv_no",""))[:12], S),
                Paragraph(str(r.get("customer",""))[:30], S),
                Paragraph(str(r.get("delivery_place",""))[:18], S),
                Paragraph(str(r.get("product",""))[:22], S),
                Paragraph(str(r.get("qty_display",""))[:10], S),
                Paragraph(str(r.get("courier",""))[:14], S),
            ])
        dt = Table(dh_rows, colWidths=[22*mm,20*mm,52*mm,30*mm,38*mm,16*mm,22*mm])
        dt.setStyle(row_style())
        elems.append(dt)

    elems.append(Spacer(1, 5*mm))
    elems.append(Paragraph(
        f"Permaweld Pvt Ltd — Confidential — {today}",
        ParagraphStyle("ft", parent=sty["Normal"], fontSize=7, textColor=colors.grey)))

    doc.build(elems)
    buf.seek(0)
    pdf_bytes = buf.read()
    filename  = f"Permaweld_Stock_Report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
    return pdf_bytes, summary_text, filename


# ════════════════════════════════════════════════════
# MAIN SEND FUNCTION — call this from dashboard or scheduler
# ════════════════════════════════════════════════════
def send_stock_report(
    email_list:   list = None,   # ["a@b.com", "c@d.com"]
    wa_list:      list = None,   # [("919876543210", "apikey123")]
    category:     str  = "All",
    subject:      str  = None,
) -> dict:
    """
    Generate stock PDF and send via email + WhatsApp.
    Returns {"email": {...}, "whatsapp": [...]}
    """
    result = {"email": None, "whatsapp": []}

    # Load config from .env if not provided
    if email_list is None:
        raw = os.getenv("REPORT_EMAIL_TO", os.getenv("ALERT_TO_EMAIL", ""))
        email_list = [e.strip() for e in raw.split(",") if e.strip()]

    if not email_list:
        return {"error": "No email configured. Set REPORT_EMAIL_TO in .env"}

    # Generate PDF
    try:
        pdf_bytes, summary_text, filename = generate_stock_pdf_and_summary(category)
    except Exception as e:
        return {"error": f"PDF generation failed: {e}"}

    today     = datetime.now().strftime("%d-%b-%Y")
    if not subject:
        subject = f"Permaweld Stock Report — {today}"

    # Send email
    if email_list:
        result["email"] = send_email_with_pdf(
            to_emails    = email_list,
            subject      = subject,
            body_text    = summary_text,
            pdf_bytes    = pdf_bytes,
            pdf_filename = filename,
        )

    # Send WhatsApp — Twilio first, CallMeBot fallback
    to_phone = WHATSAPP_TO.strip()
    if to_phone:
        if TWILIO_SID and TWILIO_TOKEN:
            wa_result = send_whatsapp_twilio(to_phone, summary_text)
        else:
            wa_phone  = os.getenv("WHATSAPP_PHONE", "").strip()
            wa_apikey = os.getenv("WHATSAPP_APIKEY", "").strip()
            if wa_phone and wa_apikey:
                wa_result = send_whatsapp(wa_phone, summary_text, wa_apikey)
            else:
                wa_result = {"success": False, "message": "No WhatsApp credentials configured"}
        result["whatsapp"].append({"phone": to_phone, **wa_result})

    return result


# ════════════════════════════════════════════════════
# SCHEDULED AUTO-SEND — run this script directly
# ════════════════════════════════════════════════════
if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Permaweld Auto Report Sender")
    parser.add_argument("--category", default="All", help="Stock category (All/OMEGA/CTRL/etc.)")
    parser.add_argument("--email",    default=None,  help="Override email (comma-separated)")
    parser.add_argument("--phone",    default=None,  help="Override WhatsApp phone")
    parser.add_argument("--apikey",   default=None,  help="Override CallMeBot API key")
    args = parser.parse_args()

    print(f"\n{'='*50}")
    print(f"Permaweld Auto Report Sender — {datetime.now().strftime('%d-%b-%Y %H:%M')}")
    print(f"{'='*50}")

    emails = [e.strip() for e in args.email.split(",")] if args.email else None
    wa     = [(args.phone, args.apikey)] if args.phone and args.apikey else None

    result = send_stock_report(
        email_list=emails,
        wa_list=wa,
        category=args.category,
    )

    print("\nEmail:", result.get("email"))
    for wa_r in result.get("whatsapp", []):
        print(f"WhatsApp {wa_r['phone']}:", wa_r.get("message"))
    if "error" in result:
        print("Error:", result["error"])
