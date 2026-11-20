"""Real bug fix, 2026-11-20 — every local `_inr`/`_fmt_inr` currency
helper across the report/email-sending code used plain Western 3-digit
comma grouping ("Rs 2,280,671") despite the "Rs" prefix implying Indian
currency. Each now reuses the ONE shared, already-tested Indian-grouping
helper (agent_core.llm.system_prompt.apply_indian_number_grouping) this
app already established elsewhere (agent_core/collection_intelligence/
payment_chaser.py, followup_draft.py) — producing real lakh/crore
grouping ("Rs 22,80,671").

No literal ₹ symbol anywhere in a PDF — confirmed by direct test
elsewhere in this fix that reportlab's default Helvetica font has no
glyph for U+20B9 and silently renders it as a black-square placeholder.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(REPO_ROOT), str(REPO_ROOT / "fastapi_service")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


class TestEachLocalHelperUsesIndianGrouping(unittest.TestCase):
    def test_daily_report_pdf_inr(self):
        from agent_core.daily_reporting.pdf_report import _inr

        self.assertEqual(_inr(20280671.03), "Rs 2,02,80,671")
        self.assertEqual(_inr(None), "NOT AVAILABLE")
        self.assertEqual(_inr("NOT_AVAILABLE"), "NOT AVAILABLE")

    def test_business_report_digest_fmt_inr(self):
        from agent_core.daily_reporting.business_report_digest import _fmt_inr

        self.assertEqual(_fmt_inr(4575096.54), "Rs 45,75,097")

    def test_daily_summary_fmt_inr(self):
        from services.daily_summary import _fmt_inr

        self.assertEqual(_fmt_inr(4575096.54), "Rs 45,75,097")

    def test_executive_pdf_fmt_inr(self):
        from agent_core.business_performance.executive_pdf import _fmt_inr

        self.assertEqual(_fmt_inr(20280671.03), "Rs 2,02,80,671")
        self.assertEqual(_fmt_inr(None), "NOT AVAILABLE")

    def test_shared_pdf_generator_base_class_inr(self):
        from utils.pdf_generator import _inr

        self.assertEqual(_inr(20280671.03), "Rs 2,02,80,671")
        self.assertEqual(_inr("not a number"), "NOT AVAILABLE")

    def test_small_values_under_5_digits_are_unaffected(self):
        """apply_indian_number_grouping()'s own documented behavior — a
        4-digit-or-shorter integer part is left exactly as Western
        grouping would already show it (nothing to group)."""
        from agent_core.daily_reporting.pdf_report import _inr

        self.assertEqual(_inr(500), "Rs 500")


class TestDailyReportPdfRendersIndianGroupingForReal(unittest.TestCase):
    """Owner's own explicit check: build the real PDF and confirm the
    ACTUAL rendered text shows Indian grouping, not just the helper
    function in isolation."""

    def test_rendered_pdf_text_shows_indian_grouped_figures_not_western(self):
        import io
        import re

        from agent_core.daily_reporting.pdf_report import DailyBusinessReportPDF
        from pypdf import PdfReader

        report = {
            "report_date": "2026-11-20",
            "outstanding": {
                "opening_total": 20280671.03, "closing_total": 20280671.03,
                "today_invoices_total": 0, "implied_payments_and_adjustments": 0,
                "customers": [], "aging": {"0-30": 10292268.23},
            },
            "stock": {
                "closing_total_units": 3583, "dispatch_today_total_qty": 0,
                "low_stock": [], "negative_stock": [], "dispatch_today": [],
            },
            "exceptions": [], "has_exceptions": False, "all_sources_fresh": True,
            "opening_setup_verified": True,
        }
        pdf_bytes = DailyBusinessReportPDF().generate_daily_business_report(report, "20 November 2026, 05:00 PM IST")
        text = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf_bytes)).pages)
        self.assertIn("Rs 2,02,80,671", text)
        self.assertIn("Rs 1,02,92,268", text)  # 10292268.23 Indian-grouped
        # Never the old Western 3-digit grouping (3+ consecutive 3-digit
        # groups after the first) anywhere in the rendered document.
        self.assertIsNone(
            re.search(r"Rs \d{1,2},\d{3},\d{3}(?!\d)", text),
            "found Western-grouped currency in the rendered PDF",
        )


if __name__ == "__main__":
    unittest.main()
