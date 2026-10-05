"""Phase 71 — Permaweld AI Jarvis: get_quotation_by_reference /
get_invoice_by_reference tool tests.

Both tools are thin, read-only wrappers added this phase around EXISTING
data reads (routers/quotation.py's own _load_log(), and the repo-root
modules_data.load_sales_invoices()) — this phase adds no new quotation or
invoice storage, computation, or write path. Every test here uses an
in-memory fixture list via unittest.mock.patch; nothing touches the real
data/quotations/quote_log.json or the real sales-invoice store.

Follows the exact import/sys.path convention tests/test_phase43_llm_
evaluation_security.py already established for reaching routers.ai_chat
from a top-level test (repo_root + fastapi_service both added to sys.path
before the lazy `from routers.quotation import ...` / `from modules_data
import ...` inside each tool function resolves at call time).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent_core.llm import tools as llm_tools  # noqa: E402


class TestRoleGating(unittest.TestCase):
    """Mirrors tests/test_phase42_claude_reasoning_layer.py's own
    is_tool_allowed() convention — central gating is checked BEFORE any
    tool executor ever runs (agent_core/llm/client.py's run_chat()), so
    these two new tool names must be correctly registered."""

    def test_quotation_tool_matches_the_real_quotation_route_roles(self):
        for role in ("md", "desk1", "desk2"):
            self.assertTrue(llm_tools.is_tool_allowed("get_quotation_by_reference", role), role)
        for role in ("desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_quotation_by_reference", role), role)

    def test_invoice_tool_matches_the_real_invoice_route_roles(self):
        for role in ("md", "desk1"):
            self.assertTrue(llm_tools.is_tool_allowed("get_invoice_by_reference", role), role)
        for role in ("desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_invoice_by_reference", role), role)

    def test_both_tools_are_advertised_in_tool_schemas(self):
        names = {s["name"] for s in llm_tools.TOOL_SCHEMAS}
        self.assertIn("get_quotation_by_reference", names)
        self.assertIn("get_invoice_by_reference", names)

    def test_arbitrary_tool_name_still_rejected_for_every_role(self):
        # Regression guard: adding new entries to TOOL_ROLE_REQUIREMENTS
        # must never accidentally open the allowlist.
        for role in ("md", "desk1", "desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_quotation_by_reference_unlimited", role))


FAKE_QUOTES = [
    {"quote_no": "Q-169/10/2026", "date": "01/10/2026", "client": "ABC Engineers", "state": "Karnataka", "grand_total": 125000.0, "file": "x.pdf", "created_at": "2026-10-01T10:00:00", "saved_by": "desk1"},
    {"quote_no": "Q-170/10/2026", "date": "02/10/2026", "client": "XYZ Pvt Ltd", "state": "Maharashtra", "grand_total": 50000.0, "file": "y.pdf", "created_at": "2026-10-02T10:00:00", "saved_by": "desk2"},
    {"quote_no": "Q-171/09/2026", "date": "15/09/2026", "client": "ABC Engineers", "state": "Karnataka", "grand_total": 75000.0, "file": "z.pdf", "created_at": "2026-09-15T10:00:00", "saved_by": "desk1"},
]

FAKE_INVOICES = [
    {"invoice_no": "INV-4582", "invoice_date": "2026-10-01", "client_name": "ABC Engineers", "items": [], "grand_total": 90000.0},
    {"invoice_no": "INV-4583", "invoice_date": "2026-10-02", "client_name": "XYZ Pvt Ltd", "items": [], "grand_total": 30000.0},
]


class TestGetQuotationByReference(unittest.TestCase):
    def test_exact_reference_match_returns_the_real_quotation(self):
        from routers.ai_chat import _tool_get_quotation_by_reference

        with patch("routers.quotation._load_log", return_value=FAKE_QUOTES):
            result = _tool_get_quotation_by_reference({"reference": "Q-169/10/2026"}, "md")
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["match_count"], 1)
        self.assertEqual(result["quotations"][0]["client"], "ABC Engineers")

    def test_partial_numeric_reference_matches_by_substring(self):
        # Real quote numbers look like "Q-169/10/2026" — a user saying just
        # "169" (as the task's own example "QT-1024" style implies) must
        # still resolve, never require the exact full formatted string.
        from routers.ai_chat import _tool_get_quotation_by_reference

        with patch("routers.quotation._load_log", return_value=FAKE_QUOTES):
            result = _tool_get_quotation_by_reference({"reference": "169"}, "md")
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["match_count"], 1)
        self.assertEqual(result["quotations"][0]["quote_no"], "Q-169/10/2026")

    def test_ambiguous_reference_returns_every_real_match_never_guesses(self):
        from routers.ai_chat import _tool_get_quotation_by_reference

        with patch("routers.quotation._load_log", return_value=FAKE_QUOTES):
            result = _tool_get_quotation_by_reference({"reference": "/10/2026"}, "md")
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["match_count"], 2)

    def test_no_match_is_honestly_not_available_never_fabricated(self):
        from routers.ai_chat import _tool_get_quotation_by_reference

        with patch("routers.quotation._load_log", return_value=FAKE_QUOTES):
            result = _tool_get_quotation_by_reference({"reference": "Q-999"}, "md")
        self.assertEqual(result["status"], "NOT_AVAILABLE")
        self.assertNotIn("quotations", result)

    def test_empty_reference_is_an_invalid_request_not_a_crash(self):
        from routers.ai_chat import _tool_get_quotation_by_reference

        result = _tool_get_quotation_by_reference({}, "md")
        self.assertEqual(result["status"], "INVALID_REQUEST")

    def test_result_is_bounded_to_at_most_five_matches(self):
        from routers.ai_chat import _tool_get_quotation_by_reference

        many = [{"quote_no": f"Q-{i}/10/2026", "client": "Bulk Co"} for i in range(20)]
        with patch("routers.quotation._load_log", return_value=many):
            result = _tool_get_quotation_by_reference({"reference": "/10/2026"}, "md")
        self.assertEqual(result["match_count"], 20)
        self.assertEqual(len(result["quotations"]), 5)


class TestGetInvoiceByReference(unittest.TestCase):
    def test_exact_reference_match_returns_the_real_invoice(self):
        from routers.ai_chat import _tool_get_invoice_by_reference

        with patch("modules_data.load_sales_invoices", return_value=FAKE_INVOICES):
            result = _tool_get_invoice_by_reference({"reference": "4582"}, "md")
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["match_count"], 1)
        self.assertEqual(result["invoices"][0]["client_name"], "ABC Engineers")

    def test_no_invoices_in_the_system_is_honestly_not_available(self):
        # Documents today's real, verified state (Phase 69/71 audit: the
        # live sales-invoice store is currently empty) — this must be
        # reported honestly, never a fabricated invoice.
        from routers.ai_chat import _tool_get_invoice_by_reference

        with patch("modules_data.load_sales_invoices", return_value=[]):
            result = _tool_get_invoice_by_reference({"reference": "4582"}, "md")
        self.assertEqual(result["status"], "NOT_AVAILABLE")

    def test_empty_reference_is_an_invalid_request_not_a_crash(self):
        from routers.ai_chat import _tool_get_invoice_by_reference

        result = _tool_get_invoice_by_reference({}, "md")
        self.assertEqual(result["status"], "INVALID_REQUEST")

    def test_never_calls_the_write_path(self):
        # Safety guard matching this phase's "read-only tool" contract:
        # save_sales_invoice must never be reachable from this tool.
        from routers.ai_chat import _tool_get_invoice_by_reference

        with patch("modules_data.load_sales_invoices", return_value=FAKE_INVOICES), patch("modules_data.save_sales_invoice") as mock_save:
            _tool_get_invoice_by_reference({"reference": "4582"}, "md")
        mock_save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
