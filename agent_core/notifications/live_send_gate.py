"""Global kill switch for every real-send path in this app.

Real incident, 2026-11-10: `test_auto_alert.py` sat at the repo root with
bare module-level code (`from run_daily_alerts import run; run()`, no
`if __name__ == "__main__":` guard) and a name matching pytest's default
`test_*.py` discovery pattern — with no `pytest.ini`/`conftest.py`
restricting collection to `tests/`, every ordinary `pytest` invocation
from the repo root (with no explicit path) re-imported it as part of
test collection, re-executing `run()` as a side effect, regardless of
`-k` filtering (collection happens before `-k` is applied). Confirmed
root cause via `.pytest_cache` timestamps and a pytest-assertion-rewrite
`.pyc` for that exact file. This sent 6 real emails + 6 real Twilio
WhatsApp messages over one night. See test_auto_alert.py's own new
home/guard and the root conftest.py safety net for the direct fixes to
that file — this module is the belt-and-suspenders fix underneath all of
it: NOTHING in this app can send a real email or WhatsApp message unless
`LIVE_SEND_ENABLED=true` is explicitly set in the environment.

Default is false (unset, "false", or anything else parses as disabled —
only the literal string "true", case-insensitive, enables sending).
Every real-send function in this app checks this FIRST, before touching
SMTP/Twilio/Green API/CallMeBot/report_sender at all. When disabled, the
caller writes to the local TEST MODE outbox
(agent_core.notifications.test_mode_outbox.send_test_mode) instead and
logs "blocked: live send disabled" — never silently drops the message,
and never raises (a disabled sender must never be the thing that crashes
a caller that was working fine before)."""
from __future__ import annotations

import os


def is_live_send_enabled() -> bool:
    return os.getenv("LIVE_SEND_ENABLED", "false").strip().lower() == "true"


# Owner request, 2026-11-20 — "I want to start receiving emails MYSELF
# only, safely." A second, independent gate checked by every real-send
# function AFTER is_live_send_enabled() passes, before touching
# SMTP/Twilio/Meta Cloud API/CallMeBot/Green API at all: even with
# LIVE_SEND_ENABLED=true, a recipient not on this list is blocked and
# recorded to the TEST MODE outbox instead, exactly like a disabled
# gate — never silently dropped, never raises. Unset/empty means NOBODY
# is allowed (fails closed, same posture as LIVE_SEND_ENABLED itself
# defaulting to disabled) — this is deliberate: the owner must opt a
# recipient IN, never opt everyone in by default.
def get_allowed_recipients() -> set[str]:
    """Comma-separated LIVE_SEND_ALLOWED_RECIPIENTS, case-insensitive,
    whitespace-trimmed — same parsing convention as REPORT_EMAIL_TO
    elsewhere in this codebase (server/src/services/scheduler.ts's own
    recipientList(), fastapi_service/routers/notifications.py)."""
    raw = os.getenv("LIVE_SEND_ALLOWED_RECIPIENTS", "")
    return {r.strip().lower() for r in raw.split(",") if r.strip()}


def is_recipient_allowed(recipient: str | None) -> bool:
    """True only if `recipient` (case-insensitive, trimmed) is in
    LIVE_SEND_ALLOWED_RECIPIENTS. Works for an email address or a
    WhatsApp number alike — this module only checks membership, never
    parses or validates the recipient's shape."""
    if not recipient:
        return False
    return recipient.strip().lower() in get_allowed_recipients()


def filter_allowed_recipients(recipients: list[str]) -> tuple[list[str], list[str]]:
    """Splits `recipients` into (allowed, blocked), preserving input
    order and each entry's original casing/whitespace. Lets a
    multi-recipient sender (report_sender.send_email_with_pdf) send
    only to the allowed subset while recording the rest to the TEST
    MODE outbox — never an all-or-nothing block just because one
    recipient in the list isn't allowlisted."""
    allowed: list[str] = []
    blocked: list[str] = []
    for r in recipients:
        (allowed if is_recipient_allowed(r) else blocked).append(r)
    return allowed, blocked


# Owner request, 2026-12-04 — OTP Stage 2 prep. Widening
# LIVE_SEND_ALLOWED_RECIPIENTS to cover desk staff would ALSO widen every
# OTHER real-send path (daily report, critical alerts, manual stock
# report) to them, since it's one flat gate shared by every sender — an
# md later adding one of these addresses to some unrelated recipient
# config would no longer be caught by anything. LOGIN_CODE_ALLOWED_
# RECIPIENTS is a second, narrower allowlist that ONLY the dedicated
# login-code send path may consult (report_sender.send_email_with_pdf's
# `allow_login_code_recipients` parameter — never a request field any
# HTTP caller can set; see that function's own docstring). Every other
# sender in this app calls is_recipient_allowed()/filter_allowed_
# recipients() above, which never looks at this second list at all.
def get_login_code_allowed_recipients() -> set[str]:
    """Comma-separated LOGIN_CODE_ALLOWED_RECIPIENTS, same parsing
    convention as get_allowed_recipients() above. Unset/empty means this
    list contributes nothing — a recipient still needs to be on the
    general LIVE_SEND_ALLOWED_RECIPIENTS OR this one, never neither."""
    raw = os.getenv("LOGIN_CODE_ALLOWED_RECIPIENTS", "")
    return {r.strip().lower() for r in raw.split(",") if r.strip()}


def is_recipient_allowed_for_login_code(recipient: str | None) -> bool:
    """True if `recipient` is on EITHER LIVE_SEND_ALLOWED_RECIPIENTS or
    LOGIN_CODE_ALLOWED_RECIPIENTS — the union. Used ONLY by the login-
    code send path; every other sender must keep using
    is_recipient_allowed() above, which never consults the second list."""
    if not recipient:
        return False
    r = recipient.strip().lower()
    return r in get_allowed_recipients() or r in get_login_code_allowed_recipients()


def filter_allowed_recipients_for_login_code(recipients: list[str]) -> tuple[list[str], list[str]]:
    """Same contract as filter_allowed_recipients() above, but checking
    the login-code union gate instead of the general allowlist alone.
    The login-code send path always calls this with exactly one
    recipient (the person logging in) — the list shape is kept only for
    parity with the general function, not because a login code is ever
    multi-recipient."""
    allowed: list[str] = []
    blocked: list[str] = []
    for r in recipients:
        (allowed if is_recipient_allowed_for_login_code(r) else blocked).append(r)
    return allowed, blocked


class LiveSendBlockedInTestsError(RuntimeError):
    """Raised by the root conftest.py's safety-net fixture when a test
    tries to construct a real SMTP connection or reach a real send/
    public-upload HTTP endpoint. Lives here, not in conftest.py itself,
    because this repo also has a tests/conftest.py (a separate, unrelated
    fixture) — `from conftest import ...` inside a test under tests/
    resolves to whichever `conftest` module Python's import system
    happened to cache first in sys.modules, which is NOT reliably the
    root one. This module has no such ambiguity."""
