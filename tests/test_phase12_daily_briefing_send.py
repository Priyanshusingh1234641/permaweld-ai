"""Phase 12, Part 8 — MD Daily Briefing manual send. Regression tests.

CRITICAL: no test here ever calls the real report_sender.send_email_with_pdf
— every test either exercises the Kill-Switch-active "skip before sending"
path, or patches send_email_with_pdf to a no-op mock before exercising the
"send" path. No real email is ever sent by this test file.

Run with:
    python -m unittest tests.test_phase12_daily_briefing_send -v
"""
from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

DB_PATH = REPO_ROOT / "data" / "permaweld.db"
STOCK_DIR = REPO_ROOT / "data" / "stock"

# Force real-import (with the genuine, unpatched get_kill_switch bound) of
# every module that does `from agent_core.operations.kill_switch import
# get_kill_switch` at ITS OWN module scope, before any test below patches
# `agent_core.operations.kill_switch.get_kill_switch`. Those modules bind
# their own local name to whatever get_kill_switch resolves to at the
# moment they are FIRST imported — if that first import happened to occur
# while a patch was active (e.g. triggered transitively by
# daily_summary()'s agent dispatch inside a `with patch(...)` block below),
# their local binding would permanently keep pointing at the mock for the
# rest of the process, corrupting unrelated tests (confirmed: this exact
# leak previously broke test_phase7_operations.py's automation-status
# test when run in the same process after this file). Importing them here,
# at module load time, before any patch exists, prevents that entirely.
import agent_core.integrations.automation_trigger  # noqa: E402,F401
import agent_core.operations.automation_status  # noqa: E402,F401
import agent_core.orchestration.multi_agent_orchestrator  # noqa: E402,F401


class TestFormatDailyBriefingEmail(unittest.TestCase):
    def test_renders_every_non_empty_section_verbatim(self):
        from services.daily_summary import format_daily_briefing_email

        briefing = {
            "generated_by": "deterministic template composition (not an LLM call)",
            "sections": {
                "sales": ["Sales line one."],
                "outstanding": ["Outstanding line one.", "Outstanding line two."],
                "stock": [],
                "risks": ["A real risk."],
                "actions": ["A real action."],
            },
        }
        subject, body = format_daily_briefing_email(briefing, "2026-09-05T09:00:00Z")
        self.assertIn("2026-09-05", subject)
        self.assertIn("Sales line one.", body)
        self.assertIn("Outstanding line one.", body)
        self.assertIn("Outstanding line two.", body)
        self.assertIn("A real risk.", body)
        self.assertIn("A real action.", body)
        self.assertIn("deterministic template composition", body)
        self.assertNotIn("STOCK", body)  # empty section must not render an empty header

    def test_never_fabricates_content_beyond_the_input_sections(self):
        from services.daily_summary import format_daily_briefing_email

        briefing = {"generated_by": "test", "sections": {"sales": [], "outstanding": [], "stock": [], "risks": [], "actions": []}}
        _, body = format_daily_briefing_email(briefing, "2026-09-05T09:00:00Z")
        for header in ("SALES", "OUTSTANDING", "STOCK", "TOP RISKS", "RECOMMENDED ACTIONS"):
            self.assertNotIn(header, body)


@unittest.skipUnless(DB_PATH.exists() and STOCK_DIR.exists(), "real data files not present in this environment")
class TestSendDailyBriefingEndpoint(unittest.TestCase):
    def test_skips_and_never_sends_when_kill_switch_is_active(self):
        from routers.notifications import DailyBriefingSendRequest, send_daily_briefing

        fake_switch = MagicMock()
        fake_switch.is_active = True
        with patch("agent_core.operations.kill_switch.get_kill_switch", return_value=fake_switch):
            with patch("report_sender.send_email_with_pdf") as mock_send:
                result = asyncio.run(send_daily_briefing(DailyBriefingSendRequest(to_emails=["test@example.com"])))
        mock_send.assert_not_called()
        self.assertEqual(result["status"], "skipped")
        self.assertIn("kill switch", result["reason"].lower())

    def test_sends_real_briefing_content_when_kill_switch_inactive(self):
        """Uses a mocked sender (never a real email) to confirm the
        composed subject/body reach the send call, and that the recipient
        list is exactly what was explicitly provided — never a default."""
        from routers.notifications import DailyBriefingSendRequest, send_daily_briefing

        fake_switch = MagicMock()
        fake_switch.is_active = False
        with patch("agent_core.operations.kill_switch.get_kill_switch", return_value=fake_switch):
            with patch("report_sender.send_email_with_pdf", return_value={"success": True}) as mock_send:
                result = asyncio.run(send_daily_briefing(DailyBriefingSendRequest(to_emails=["md@example.com"])))
        mock_send.assert_called_once()
        call_args = mock_send.call_args[0]
        self.assertEqual(call_args[0], ["md@example.com"])
        self.assertIn("Permaweld Daily Briefing", call_args[1])
        self.assertEqual(result["status"], "sent")
        self.assertEqual(result["recipients"], ["md@example.com"])


if __name__ == "__main__":
    unittest.main()
