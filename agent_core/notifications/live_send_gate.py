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


class LiveSendBlockedInTestsError(RuntimeError):
    """Raised by the root conftest.py's safety-net fixture when a test
    tries to construct a real SMTP connection or reach a real send/
    public-upload HTTP endpoint. Lives here, not in conftest.py itself,
    because this repo also has a tests/conftest.py (a separate, unrelated
    fixture) — `from conftest import ...` inside a test under tests/
    resolves to whichever `conftest` module Python's import system
    happened to cache first in sys.modules, which is NOT reliably the
    root one. This module has no such ambiguity."""
