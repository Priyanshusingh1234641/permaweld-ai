"""Root-level pytest safety net.

Real incident, 2026-11-10: `test_auto_alert.py` used to sit at the repo
root with bare module-level code (no `if __name__ == "__main__":`
guard) and a name matching pytest's default `test_*.py` discovery
pattern. With no `pytest.ini`/`setup.cfg`/`pyproject.toml` anywhere in
this repo restricting collection to `tests/`, every ordinary `pytest`
invocation from the repo root — even one scoped with `-k`, since
collection happens before `-k` filtering is applied — re-imported that
file as part of test collection, which executed `run_daily_alerts.run()`
as a side effect of the import itself. That sent 6 real Gmail emails and
6 real Twilio WhatsApp messages over one night. Confirmed via
`.pytest_cache` timestamps lining up with `logs/auto_alert_log.txt`'s
own send timestamps, and a pytest-assertion-rewrite `.pyc`
(`test_auto_alert.cpython-314-pytest-9.1.1.pyc`) proving pytest's own
collector had imported that exact file.

Fixed at the source: the file is now `scripts/manual_send_test_alert.py`
(renamed so no part of it matches a pytest test-file pattern, moved out
of the root, and given an `if __name__ == "__main__":` guard — see that
file). Every real-send function in this app now also checks
`agent_core.notifications.live_send_gate.is_live_send_enabled()` first
(default false) before touching SMTP/Twilio/Green API/CallMeBot.

This file is the belt-and-suspenders safety net underneath BOTH of
those fixes, for the entire test session — so a future test, or a
future real-send code path that forgets to call the gate, still cannot
send anything real while pytest is running:

1. Forces `LIVE_SEND_ENABLED=false` in the environment for the whole
   session, overriding anything in `.env` — set here, at conftest
   import time, which pytest guarantees happens before any test module
   is collected/imported, and therefore before any test module's own
   `load_dotenv()` call. `python-dotenv`'s `load_dotenv()` does not
   override an already-set `os.environ` value unless `override=True` is
   passed (confirmed: no caller in this codebase passes that), so this
   value sticks for the whole run regardless of what any module loads
   afterward.
2. An autouse fixture that replaces `smtplib.SMTP`/`smtplib.SMTP_SSL`
   with a stand-in that raises loudly if actually constructed — a real
   send during a test should be structurally impossible (every sender is
   gated), so if this ever fires it means either a test is exercising a
   real send path without mocking SMTP itself (fix the test) or a code
   path forgot to call the gate (fix the code). A test that legitimately
   wants to verify SMTP-calling behavior should mock
   `smtplib.SMTP`/`SMTP_SSL` itself (as every existing test already
   does) — that test-local mock correctly overrides this fixture for its
   own scope and reverts back to this blocking stand-in afterward, not
   to the real class.
3. The same guard for the real HTTP endpoints the WhatsApp/public-upload
   code paths call directly via `urllib.request.urlopen` (Twilio, Green
   API, CallMeBot — `report_sender.py`'s own Twilio path uses the
   `twilio` SDK instead, which is not installed in this environment and
   so is already structurally incapable of sending; guarded here too in
   case that ever changes). Scoped to those specific hosts, not a
   blanket block, so unrelated real urlopen/requests usage elsewhere in
   this app's own test suite (e.g. health_monitor.py's HTTP health
   checks) is unaffected.
"""
from __future__ import annotations

import os
import smtplib
import urllib.request

import pytest

from agent_core.notifications.live_send_gate import LiveSendBlockedInTestsError

os.environ["LIVE_SEND_ENABLED"] = "false"

_BLOCKED_SEND_HOSTS = (
    "api.twilio.com",
    "api.green-api.com",
    "api.callmebot.com",
    # Defense in depth — these were the public PDF-upload hosts removed
    # from utils/whatsapp_sender.py's own _upload_pdf() on 2026-11-10;
    # kept here so a future re-introduction of that capability still
    # can't reach them during a test run.
    "file.io",
    "0x0.st",
    "gofile.io",
)


class _BlockedSMTP:
    def __init__(self, *args, **kwargs):
        raise LiveSendBlockedInTestsError(
            f"A test tried to construct a real smtplib connection (args={args!r}, kwargs={kwargs!r}). "
            "Mock smtplib.SMTP/SMTP_SSL directly in the test that needs this, or inject a "
            "send_email_fn — a real send must never run during tests."
        )


@pytest.fixture(autouse=True)
def _block_real_sends_during_tests(monkeypatch):
    monkeypatch.setattr(smtplib, "SMTP_SSL", _BlockedSMTP)
    monkeypatch.setattr(smtplib, "SMTP", _BlockedSMTP)

    real_urlopen = urllib.request.urlopen

    def _guarded_urlopen(url, *args, **kwargs):
        url_str = url if isinstance(url, str) else getattr(url, "full_url", str(url))
        if any(host in url_str for host in _BLOCKED_SEND_HOSTS):
            raise LiveSendBlockedInTestsError(
                f"A test tried to make a real HTTP call to a live-send/public-upload endpoint: {url_str}"
            )
        return real_urlopen(url, *args, **kwargs)

    monkeypatch.setattr(urllib.request, "urlopen", _guarded_urlopen)
