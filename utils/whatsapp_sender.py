"""
Permaweld WhatsApp Sender
Supports: Twilio (recommended) + Green API + CallMeBot

Twilio Setup (Most Reliable - Free $15 credit to start):
  1. Sign up at https://www.twilio.com/try-twilio
  2. Go to Console → Messaging → Try it out → Send a WhatsApp message
  3. Follow sandbox steps: send "join <keyword>" to +14155238886 from your WhatsApp
  4. Copy Account SID and Auth Token from Console homepage
  5. Add to .env:
       TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxx
       TWILIO_AUTH_TOKEN=your_auth_token
       TWILIO_WHATSAPP_FROM=whatsapp:+14155238886
       WHATSAPP_TO=91XXXXXXXXXX

Green API Setup (Free 1500 msg/month):
  1. Go to https://console.green-api.com → Sign Up
  2. Create Instance → Scan QR with WhatsApp
  3. Add to .env: GREENAPI_ID=xxx  GREENAPI_TOKEN=xxx  WHATSAPP_TO=91XXXXXXXXXX

CallMeBot Setup (Free fallback):
  1. Save +34 644 39 00 01 in contacts
  2. Send "I allow callmebot to send me messages" from recipient WhatsApp
  3. Add to .env: WHATSAPP_PHONE=91XXXXXXXXXX  WHATSAPP_APIKEY=xxxxxx
"""

import os
import json
import base64
import urllib.request
import urllib.parse
from dotenv import load_dotenv

load_dotenv()

# ── Twilio credentials ────────────────────────────────────────────────────────
TWILIO_SID   = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
TWILIO_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
TWILIO_FROM  = os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886").strip()
WHATSAPP_TO  = os.getenv("WHATSAPP_TO", os.getenv("WHATSAPP_PHONE", "")).strip()

# ── Green API credentials ─────────────────────────────────────────────────────
GREENAPI_ID    = os.getenv("GREENAPI_ID", "").strip()
GREENAPI_TOKEN = os.getenv("GREENAPI_TOKEN", "").strip()

# ── CallMeBot credentials ─────────────────────────────────────────────────────
CMB_PHONE  = os.getenv("WHATSAPP_PHONE", "").strip()
CMB_APIKEY = os.getenv("WHATSAPP_APIKEY", "").strip()


# ── Provider functions ────────────────────────────────────────────────────────

def _send_twilio(message: str, to_number: str = None, media_url: str = None) -> dict:
    """Send via Twilio WhatsApp REST API. Optionally attach a media file (PDF, image)."""
    _to = (to_number or WHATSAPP_TO).strip().lstrip("+")
    if not TWILIO_SID or not TWILIO_TOKEN:
        return {"success": False, "message": "TWILIO_ACCOUNT_SID or TWILIO_AUTH_TOKEN not set in .env"}
    if not _to:
        return {"success": False, "message": "WHATSAPP_TO not set in .env"}
    try:
        url    = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_SID}/Messages.json"
        params = {
            "From": TWILIO_FROM,
            "To":   f"whatsapp:+{_to}",
            "Body": message[:1600],
        }
        if media_url:
            params["MediaUrl"] = media_url
        data  = urllib.parse.urlencode(params).encode("utf-8")
        creds = base64.b64encode(f"{TWILIO_SID}:{TWILIO_TOKEN}".encode()).decode()
        req   = urllib.request.Request(
            url, data=data,
            headers={"Authorization": f"Basic {creds}",
                     "Content-Type": "application/x-www-form-urlencoded"}
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        sid    = result.get("sid", "")
        status = result.get("status", "")
        if sid:
            return {"success": True, "message": f"Sent via Twilio (SID: {sid[:12]}..., Status: {status})"}
        return {"success": False, "message": f"Twilio: {result.get('message', str(result))[:200]}"}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        try:
            err = json.loads(body)
            return {"success": False, "message": f"Twilio error {e.code}: {err.get('message', body[:200])}"}
        except:
            return {"success": False, "message": f"Twilio HTTP {e.code}: {body[:200]}"}
    except Exception as e:
        return {"success": False, "message": f"Twilio error: {e}"}


def _upload_pdf(filepath: str) -> str:
    """Real safety fix, 2026-11-10 (owner's explicit instruction): this
    used to upload the PDF to one of three PUBLIC, anonymous third-party
    file hosts (file.io, 0x0.st, gofile.io) to get a shareable link —
    real business data (stock/billing reports) going to a public host by
    design. That capability is removed, not just disabled: there is no
    code path left in this file that uploads a file anywhere. Always
    returns "" (no public URL) — `send_whatsapp_with_pdf()`'s own
    text-only fallback already handles a missing URL honestly ("PDF
    upload failed — check dashboard to download.")."""
    return ""


def send_whatsapp_with_pdf(pdf_path: str, caption: str = "", to_number: str = None) -> dict:
    """
    Generate a public URL for the PDF and send it via WhatsApp as an attachment.
    Falls back to sending a text message with download link if media fails.
    """
    from agent_core.notifications.live_send_gate import is_live_send_enabled

    _to_for_block = (to_number or WHATSAPP_TO or "").strip()
    if not is_live_send_enabled():
        try:
            from agent_core.notifications.test_mode_outbox import send_test_mode

            send_test_mode(channel="whatsapp", to=[_to_for_block] if _to_for_block else [], subject=None, body=caption or f"[PDF] {pdf_path}", source="whatsapp_sender", attachment_name=pdf_path, reason="blocked: live send disabled")
        except Exception:  # noqa: BLE001
            pass
        return {"success": False, "provider": "none", "message": "blocked: live send disabled", "pdf_url": ""}

    from agent_core.notifications.live_send_gate import is_recipient_allowed

    if not is_recipient_allowed(_to_for_block):
        try:
            from agent_core.notifications.test_mode_outbox import send_test_mode

            send_test_mode(channel="whatsapp", to=[_to_for_block] if _to_for_block else [], subject=None, body=caption or f"[PDF] {pdf_path}", source="whatsapp_sender", attachment_name=pdf_path, reason="blocked: not in allowlist")
        except Exception:  # noqa: BLE001
            pass
        return {"success": False, "provider": "none", "message": "blocked: not in allowlist", "pdf_url": ""}

    from datetime import datetime as _dt
    _now = _dt.now().strftime("%d %b %Y  |  %I:%M %p")

    # Upload PDF — real safety fix, 2026-11-10: _upload_pdf() no longer
    # uploads anywhere (used to go to a public third-party host); always
    # returns "".
    pub_url = _upload_pdf(pdf_path)

    if not caption:
        caption = "\n".join([
            "━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "*PERMAWELD PVT. LTD.*",
            "📄 Daily Stock & Billing Report",
            f"_{_now}_",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━",
        ])

    _to = (to_number or WHATSAPP_TO).strip().lstrip("+")

    # Try Twilio with media_url (PDF as attachment)
    if TWILIO_SID and TWILIO_TOKEN and _to and pub_url:
        result = _send_twilio(caption, _to, media_url=pub_url)
        if result["success"]:
            return {**result, "provider": "twilio", "pdf_url": pub_url}

    # Twilio text-only with link
    if TWILIO_SID and TWILIO_TOKEN and _to:
        link_msg = caption + (f"\n\n🔗 Download PDF:\n{pub_url}" if pub_url else "\n\n⚠️ PDF upload failed — check dashboard to download.")
        result = _send_twilio(link_msg, _to)
        if result["success"]:
            return {**result, "provider": "twilio", "pdf_url": pub_url}

    # Green API with link
    if GREENAPI_ID and GREENAPI_TOKEN and _to:
        link_msg = caption + (f"\n\n🔗 Download PDF:\n{pub_url}" if pub_url else "")
        result = _send_green_api(link_msg, _to)
        if result["success"]:
            return {**result, "provider": "green_api", "pdf_url": pub_url}

    return {"success": False, "provider": "none", "message": "No WhatsApp provider configured.", "pdf_url": pub_url}


def _send_green_api(message: str, to_number: str = None) -> dict:
    """Send via Green API."""
    _to = (to_number or WHATSAPP_TO).strip().lstrip("+")
    if not GREENAPI_ID or not GREENAPI_TOKEN:
        return {"success": False, "message": "GREENAPI_ID or GREENAPI_TOKEN not set in .env"}
    if not _to:
        return {"success": False, "message": "WHATSAPP_TO not set in .env"}
    try:
        url = f"https://api.green-api.com/waInstance{GREENAPI_ID}/sendMessage/{GREENAPI_TOKEN}"
        payload = json.dumps({"chatId": f"{_to}@c.us", "message": message[:4000]}).encode("utf-8")
        req = urllib.request.Request(url, data=payload,
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp_json = json.loads(resp.read().decode("utf-8"))
        if resp_json.get("idMessage"):
            return {"success": True, "message": f"Sent via Green API to {_to}"}
        return {"success": False, "message": f"Green API: {str(resp_json)[:200]}"}
    except Exception as e:
        return {"success": False, "message": f"Green API error: {e}"}


def _send_callmebot(message: str, phone: str = None, apikey: str = None) -> dict:
    """Send via CallMeBot."""
    _phone  = (phone  or CMB_PHONE).strip().lstrip("+")
    _apikey = (apikey or CMB_APIKEY).strip()
    if not _phone or not _apikey:
        return {"success": False, "message": "WHATSAPP_PHONE or WHATSAPP_APIKEY not set in .env"}
    try:
        encoded = urllib.parse.quote(message[:1500])
        url = f"https://api.callmebot.com/whatsapp.php?phone={_phone}&text={encoded}&apikey={_apikey}"
        with urllib.request.urlopen(url, timeout=15) as resp:
            resp_text = resp.read().decode("utf-8")
        if "Message sent" in resp_text or "queued" in resp_text.lower():
            return {"success": True, "message": f"Sent via CallMeBot to {_phone}"}
        return {"success": False, "message": f"CallMeBot: {resp_text[:200]}"}
    except Exception as e:
        return {"success": False, "message": f"CallMeBot error: {e}"}


# ── Main sender ───────────────────────────────────────────────────────────────

def send_whatsapp(message: str, to_number: str = None) -> dict:
    """
    Send WhatsApp message. Priority: Twilio → Green API → CallMeBot.
    Returns {"success": bool, "message": str, "provider": str}
    """
    _to = (to_number or WHATSAPP_TO or CMB_PHONE).strip().lstrip("+") if (to_number or WHATSAPP_TO or CMB_PHONE) else ""

    # Real incident, 2026-11-10 — see agent_core/notifications/
    # live_send_gate.py's own docstring. This is the ONE shared WhatsApp
    # send function (Twilio/Green API/CallMeBot) reused by
    # legacy/run_daily_alerts.py, legacy/run_evening_summary.py, and
    # legacy/run_pdf_report.py (moved there, Item 8e — dead/unregistered,
    # kept for reference) — gating here covers all three real callers at once.
    from agent_core.notifications.live_send_gate import is_live_send_enabled

    if not is_live_send_enabled():
        try:
            from agent_core.notifications.test_mode_outbox import send_test_mode

            send_test_mode(channel="whatsapp", to=[_to] if _to else [], subject=None, body=message, source="whatsapp_sender", reason="blocked: live send disabled")
        except Exception:  # noqa: BLE001
            pass
        return {"success": False, "provider": "none", "message": "blocked: live send disabled"}

    from agent_core.notifications.live_send_gate import is_recipient_allowed

    if not is_recipient_allowed(_to):
        try:
            from agent_core.notifications.test_mode_outbox import send_test_mode

            send_test_mode(channel="whatsapp", to=[_to] if _to else [], subject=None, body=message, source="whatsapp_sender", reason="blocked: not in allowlist")
        except Exception:  # noqa: BLE001
            pass
        return {"success": False, "provider": "none", "message": "blocked: not in allowlist"}

    # 1. Twilio (most reliable)
    if TWILIO_SID and TWILIO_TOKEN and _to:
        result = _send_twilio(message, _to)
        if result["success"]:
            return {**result, "provider": "twilio"}

    # 2. Green API
    if GREENAPI_ID and GREENAPI_TOKEN and _to:
        result = _send_green_api(message, _to)
        if result["success"]:
            return {**result, "provider": "green_api"}

    # 3. CallMeBot
    if CMB_PHONE and CMB_APIKEY:
        result = _send_callmebot(message)
        return {**result, "provider": "callmebot"}

    return {
        "success": False,
        "provider": "none",
        "message": "No WhatsApp provider configured. Set up Twilio, Green API, or CallMeBot in .env"
    }


def get_setup_status() -> dict:
    """Returns which providers are configured."""
    twilio_ok = bool(TWILIO_SID and TWILIO_TOKEN and WHATSAPP_TO)
    green_ok  = bool(GREENAPI_ID and GREENAPI_TOKEN and WHATSAPP_TO)
    cmb_ok    = bool(CMB_PHONE and CMB_APIKEY)

    if twilio_ok:   active = "twilio"
    elif green_ok:  active = "green_api"
    elif cmb_ok:    active = "callmebot"
    else:           active = "none"

    return {
        "twilio": {
            "configured": twilio_ok,
            "sid":   TWILIO_SID[:8] + "..." if TWILIO_SID else None,
            "from":  TWILIO_FROM,
            "to":    WHATSAPP_TO or None,
            "token": "✓" if TWILIO_TOKEN else None,
        },
        "green_api": {
            "configured": green_ok,
            "id":    GREENAPI_ID[:6] + "..." if GREENAPI_ID else None,
            "to":    WHATSAPP_TO or None,
        },
        "callmebot": {
            "configured": cmb_ok,
            "phone":  CMB_PHONE or None,
            "apikey": CMB_APIKEY[:4] + "..." if CMB_APIKEY else None,
        },
        "any_configured": twilio_ok or green_ok or cmb_ok,
        "active_provider": active,
    }
