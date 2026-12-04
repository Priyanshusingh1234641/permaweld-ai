from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai

router = APIRouter()


@router.get("/whatsapp-status")
def whatsapp_status():
    from utils.whatsapp_sender import get_setup_status
    return get_setup_status()


class WhatsAppRequest(BaseModel):
    message: str
    to_number: str | None = None


@router.post("/send-whatsapp")
async def send_whatsapp(body: WhatsAppRequest):
    from utils.whatsapp_sender import send_whatsapp as _send
    return await run_in_threadpool(_send, body.message, body.to_number)


class EmailRequest(BaseModel):
    to_emails: list[str]
    subject: str
    body_text: str
    # Optional override of the "From" display name — server/src/services/
    # notify.ts's login-code send uses this to show "Permaweld Security"
    # instead of the default "Permaweld Reports" shared by every other
    # caller of this endpoint (daily/stock reports, briefings), which get
    # report_sender.send_email_with_pdf()'s own default unchanged.
    from_name: str | None = None


@router.post("/send-email")
async def send_email(body: EmailRequest):
    from report_sender import send_email_with_pdf
    kwargs = {"from_name": body.from_name} if body.from_name else {}
    return await run_in_threadpool(
        send_email_with_pdf, body.to_emails, body.subject, body.body_text, b"", "report.pdf", "", **kwargs
    )


class LoginCodeEmailRequest(BaseModel):
    to_email: str
    subject: str
    body_text: str
    from_name: str | None = None


# Owner request, 2026-12-04 (OTP Stage 2 prep) — the ONE dedicated send
# path allowed to check LOGIN_CODE_ALLOWED_RECIPIENTS (union with the
# general LIVE_SEND_ALLOWED_RECIPIENTS — see report_sender.send_email_
# with_pdf's own docstring for allow_login_code_recipients). Deliberately
# a SEPARATE route from /send-email above, not a shared "purpose" field
# on EmailRequest: no request body anywhere lets a caller opt itself
# into the wider allowlist — only server/src/services/notify.ts's
# sendLoginCode() calls this route at all; alertMd() and every other
# sender in this app still goes through /send-email above, which always
# passes allow_login_code_recipients=False (the default).
@router.post("/send-login-code")
async def send_login_code(body: LoginCodeEmailRequest):
    from report_sender import send_email_with_pdf
    kwargs = {"from_name": body.from_name} if body.from_name else {}
    return await run_in_threadpool(
        send_email_with_pdf, [body.to_email], body.subject, body.body_text, b"", "report.pdf", "",
        allow_login_code_recipients=True, **kwargs,
    )


class DailyBriefingSendRequest(BaseModel):
    to_emails: list[str]


@router.post("/send-daily-briefing")
async def send_daily_briefing(body: DailyBriefingSendRequest):
    """Phase 12, Part 8 — MD Daily Briefing, MANUAL TRIGGER ONLY.

    Deliberately NOT a scheduled job: the Approval Engine has no real
    production caller anywhere in this codebase today (confirmed this
    phase), so routing a brand-new automatic send through it would be its
    first live use — an unnecessary integration risk for a Phase 12
    feature. Instead this endpoint requires an explicit human click AND an
    explicit, human-provided recipient list (never a hardcoded or
    env-default recipient) every single time, and is still Kill-Switch
    gated exactly like the 3 legacy scheduled jobs
    (server/src/services/scheduler.ts) — the same safety property, achieved
    without adding a second automatic sender.

    The content itself is the exact same real, deterministic
    build_daily_briefing() output already shown on Command Center — nothing
    new is composed or invented here.
    """
    from agent_core.operations.kill_switch import get_kill_switch
    from routers.agent_core_test import DailySummaryRequest, daily_summary
    from services.daily_summary import format_daily_briefing_email

    if get_kill_switch().is_active:
        return {"status": "skipped", "reason": "Automation kill switch is active."}

    summary = daily_summary(DailySummaryRequest(role="md"))
    subject, body_text = format_daily_briefing_email(summary["briefing"], summary["generated_at"])

    from report_sender import send_email_with_pdf

    result = await run_in_threadpool(send_email_with_pdf, body.to_emails, subject, body_text, b"", "briefing.pdf", "")
    return {"status": "sent", "recipients": body.to_emails, "send_result": result}


class StockReportRequest(BaseModel):
    email_list: list[str] | None = None
    category: str = "All"
    send_email: bool = True
    send_whatsapp: bool = False
    to_number: str | None = None


@router.post("/send-stock-report")
async def send_stock_report_route(body: StockReportRequest):
    def run():
        from report_sender import generate_stock_pdf_and_summary
        result: dict = {}
        pdf_bytes, summary_text, filename = generate_stock_pdf_and_summary(body.category)

        if body.send_email:
            from report_sender import send_email_with_pdf
            email_list = body.email_list
            if not email_list:
                import os
                raw = os.getenv("REPORT_EMAIL_TO", os.getenv("ALERT_TO_EMAIL", ""))
                email_list = [e.strip() for e in raw.split(",") if e.strip()]
            if email_list:
                result["email"] = send_email_with_pdf(email_list, filename, summary_text, pdf_bytes, filename)
            else:
                result["email"] = {"success": False, "message": "No email configured"}

        if body.send_whatsapp:
            from utils.whatsapp_sender import send_whatsapp as _send
            result["whatsapp"] = _send(summary_text[:1000], body.to_number)

        return result

    return await run_in_threadpool(run)
