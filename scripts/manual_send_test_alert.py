"""
Manual, one-off credential check for the real email/WhatsApp senders.
Run explicitly from a terminal: python scripts/manual_send_test_alert.py

Real incident, 2026-11-10: this file used to be test_auto_alert.py, sitting
at the repo root with NO `if __name__ == "__main__":` guard — its
`run()` call executed at bare MODULE IMPORT time. Its old name matched
pytest's default `test_*.py` discovery pattern, and with no
pytest.ini/conftest.py restricting collection to tests/, every ordinary
`pytest` run from the repo root (even one scoped with `-k`, since
collection happens before `-k` filtering) re-imported it — re-executing
`run()` as a side effect — sending 6 real emails and 6 real Twilio
WhatsApp messages over one night (see reference/ for the incident
report). Fixed two ways, independently: (1) moved out of the repo root
and renamed so no part of it matches a pytest test-file pattern; (2) the
`if __name__ == "__main__":` guard below, so even a plain `import` of
this module (by anything, including a future pytest run that somehow
still finds it) does nothing until it's explicitly run as a script.
Belt-and-suspenders beneath both: `run_daily_alerts.run()` itself now
goes through agent_core/notifications/live_send_gate.py — unless
LIVE_SEND_ENABLED=true is explicitly set, running this script queues to
the local TEST MODE outbox instead of sending anything real.

MASTER TASK v3, Item 8e (2026-11-10): run_daily_alerts.py itself moved to
legacy/ (confirmed dead/unregistered — no scheduled task runs it) — import
updated to match; this script's own behavior/guard is unchanged.
"""
import sys

sys.path.insert(0, r"C:\Users\rajpu\Desktop\permaweld_ai")


def main() -> bool:
    print("Testing Permaweld Auto Alert...")
    print("=" * 40)

    from legacy.run_daily_alerts import run

    success = run()

    if success:
        print("\n✅ Test successful! Check MD email inbox.")
    else:
        print("\n❌ Test did not send a real message — check LIVE_SEND_ENABLED and .env credentials.")
        print("\nRequired in .env file:")
        print("  LIVE_SEND_ENABLED=true   (deliberately NOT set by default — see live_send_gate.py)")
        print("  GMAIL_USER=your_gmail@gmail.com")
        print("  GMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx")
        print("  ALERT_TO_EMAIL=md_email@company.com")
    return success


if __name__ == "__main__":
    main()
