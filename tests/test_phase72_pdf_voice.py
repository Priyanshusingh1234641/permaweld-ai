"""Phase 72 — PHASE72_PDF_VOICE_TESTS.

Tests the three new PDF-by-voice tools: generate_quotation_pdf (fastapi_
service/routers/ai_chat.py), generate_customer_history_pdf and
generate_sales_report_pdf (agent_core/llm/tools.py). Every test proves
the SAME thing from a different angle: these tools never generate a PDF
themselves (no second generator) — they only resolve/authorize and hand
back the EXISTING, unchanged download endpoint's own URL.

Follows tests/test_phase43_llm_evaluation_security.py's own established
sys.path convention for reaching routers.ai_chat from a top-level test.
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

FAKE_QUOTES = [
    {"quote_no": "Q-22", "client": "ABC Engineers"},
    {"quote_no": "Q-23", "client": "XYZ Pvt Ltd"},
]


class TestGenerateQuotationPdf(unittest.TestCase):
    def _call(self, reference: str):
        from routers.ai_chat import _tool_generate_quotation_pdf

        with patch("routers.quotation._load_log", return_value=FAKE_QUOTES):
            return _tool_generate_quotation_pdf({"reference": reference}, "md")

    def test_real_match_returns_pdf_ready_with_the_existing_download_endpoint_url(self):
        result = self._call("Q-22")
        self.assertEqual(result["status"], "PDF_READY")
        self.assertEqual(result["download_url"], "/api/quotation/download/Q-22")
        self.assertEqual(result["ui_action"]["type"], "GENERATE_QUOTATION_PDF")
        self.assertEqual(result["ui_action"]["parameters"]["download_url"], "/api/quotation/download/Q-22")

    def test_never_calls_the_real_pdf_generator_itself(self):
        # The tool must resolve+link only — generation happens later, once,
        # when the frontend actually fetches download_url.
        with patch("routers.quotation._load_log", return_value=FAKE_QUOTES), patch("services.quotation_pdf.generate_quotation_pdf") as mock_gen:
            from routers.ai_chat import _tool_generate_quotation_pdf

            _tool_generate_quotation_pdf({"reference": "Q-22"}, "md")
        mock_gen.assert_not_called()

    def test_no_match_is_honestly_not_available(self):
        result = self._call("Q-999")
        self.assertEqual(result["status"], "NOT_AVAILABLE")
        self.assertNotIn("download_url", result)

    def test_ambiguous_reference_asks_rather_than_picking_one(self):
        result = self._call("Q-2")  # matches both Q-22 and Q-23
        self.assertEqual(result["status"], "AMBIGUOUS")
        self.assertEqual(result["match_count"], 2)
        self.assertNotIn("download_url", result)

    def test_empty_reference_is_invalid_request_not_a_crash(self):
        from routers.ai_chat import _tool_generate_quotation_pdf

        result = _tool_generate_quotation_pdf({}, "md")
        self.assertEqual(result["status"], "INVALID_REQUEST")

    def test_quote_no_with_special_characters_is_url_encoded_in_the_download_link(self):
        with patch("routers.quotation._load_log", return_value=[{"quote_no": "Q-01/04/2026", "client": "X"}]):
            from routers.ai_chat import _tool_generate_quotation_pdf

            result = _tool_generate_quotation_pdf({"reference": "Q-01/04/2026"}, "md")
        self.assertNotIn("/Q-01/04/2026", result["download_url"])  # raw slash would break the path
        self.assertIn("Q-01", result["download_url"])


class TestGenerateCustomerHistoryPdf(unittest.TestCase):
    def test_verified_customer_returns_pdf_ready_with_the_existing_reports_endpoint_url(self):
        fake_identity = {"resolved": True, "canonical_customer_id": "cust_1", "display_name": "ABC Engineers", "match_names": {"abc engineers"}}
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=fake_identity):
            result = llm_tools.tool_generate_customer_history_pdf({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["status"], "PDF_READY")
        self.assertEqual(result["download_url"], "/api/reports/client/ABC%20Engineers")
        self.assertEqual(result["ui_action"]["type"], "GENERATE_CUSTOMER_HISTORY_PDF")

    def test_unverified_customer_returns_the_real_explanation_never_a_pdf(self):
        fake_identity = {"resolved": False, "status": "MATCH_REVIEW_REQUIRED", "reason": "pending MD review"}
        with patch("agent_core.llm.tools._resolve_customer_identity", return_value=fake_identity):
            result = llm_tools.tool_generate_customer_history_pdf({"customer_name": "Maybe Corp"}, "md")
        self.assertEqual(result["status"], "MATCH_REVIEW_REQUIRED")
        self.assertNotIn("download_url", result)


class TestGenerateSalesReportPdf(unittest.TestCase):
    def test_no_filter_returns_the_base_endpoint_url_matching_the_real_pages_default(self):
        result = llm_tools.tool_generate_sales_report_pdf({}, "md")
        self.assertEqual(result["status"], "PDF_READY")
        self.assertEqual(result["download_url"], "/api/reports/monthly")

    def test_month_and_year_are_encoded_into_the_query_string(self):
        result = llm_tools.tool_generate_sales_report_pdf({"month": "September", "year": 2026}, "md")
        self.assertIn("month=September", result["download_url"])
        self.assertIn("year=2026", result["download_url"])
        self.assertTrue(result["download_url"].startswith("/api/reports/monthly?"))

    def test_invalid_month_type_is_rejected_not_silently_coerced(self):
        result = llm_tools.tool_generate_sales_report_pdf({"month": 9}, "md")
        self.assertEqual(result["status"], "INVALID_REQUEST")

    def test_invalid_year_type_is_rejected_not_silently_coerced(self):
        result = llm_tools.tool_generate_sales_report_pdf({"year": "2026"}, "md")
        self.assertEqual(result["status"], "INVALID_REQUEST")


class TestPdfToolRoleGating(unittest.TestCase):
    def test_generate_quotation_pdf_matches_quotation_roles(self):
        for role in ("md", "desk1", "desk2"):
            self.assertTrue(llm_tools.is_tool_allowed("generate_quotation_pdf", role), role)
        for role in ("desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("generate_quotation_pdf", role), role)

    def test_generate_customer_history_pdf_is_md_only_matching_reports_routes(self):
        self.assertTrue(llm_tools.is_tool_allowed("generate_customer_history_pdf", "md"))
        for role in ("desk1", "desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("generate_customer_history_pdf", role), role)

    def test_generate_sales_report_pdf_is_md_only_matching_reports_routes(self):
        self.assertTrue(llm_tools.is_tool_allowed("generate_sales_report_pdf", "md"))
        for role in ("desk1", "desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("generate_sales_report_pdf", role), role)

    def test_all_three_pdf_tools_are_advertised_in_tool_schemas(self):
        names = {s["name"] for s in llm_tools.TOOL_SCHEMAS}
        for name in ("generate_quotation_pdf", "generate_customer_history_pdf", "generate_sales_report_pdf"):
            self.assertIn(name, names)


if __name__ == "__main__":
    unittest.main()
