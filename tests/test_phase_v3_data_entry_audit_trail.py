"""MASTER TASK v3, Part 7 — audit trail for manual Data Entry saves.

Real gap found: /data-entry/sales, /billing, /tender, /stock-in,
/stock-dispatch, /tender-submission all recorded a "Saved At" timestamp
but never WHO made the entry — Express never even forwarded the real
authenticated username to FastAPI for these routes (only the pre-
existing sales-import commit did). Fixed by threading `username`
through each Pydantic model and logging via the same established
activity-logging convention sales_excel_import.py's own _log_import()
already uses — never a new mechanism, and never a new column in the
shared Excel schemas (a real, separate risk this deliberately avoids).
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "fastapi_service") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))


class TestLogManualEntry(unittest.TestCase):
    def test_calls_persist_activity_log_with_the_real_username_and_fields(self):
        import routers.data_entry as data_entry

        with patch("agent_core.integrations.activity_logging.persist_activity_log") as mock_persist, \
             patch("agent_core.integrations.activity_logging.build_activity_log") as mock_build:
            data_entry._log_manual_entry("sales", "desk1.user", {"client_name": "Acme Co", "grand_total": 1500})

        mock_persist.assert_called_once()
        mock_build.assert_called_once()
        _, kwargs = mock_build.call_args
        self.assertEqual(kwargs["agent_name"], "ManualDataEntry")
        self.assertEqual(kwargs["trigger"], "sales")
        self.assertIn("desk1.user", kwargs["context_summary"])
        self.assertEqual(kwargs["result"].data["entered_by"], "desk1.user")
        self.assertEqual(kwargs["result"].data["client_name"], "Acme Co")

    def test_blank_username_logs_as_unknown_never_crashes(self):
        import routers.data_entry as data_entry

        with patch("agent_core.integrations.activity_logging.persist_activity_log"), \
             patch("agent_core.integrations.activity_logging.build_activity_log") as mock_build:
            data_entry._log_manual_entry("sales", "", {})

        self.assertEqual(mock_build.call_args.kwargs["result"].data["entered_by"], "unknown")

    def test_a_logging_failure_never_raises_out_of_the_function(self):
        import routers.data_entry as data_entry

        with patch("agent_core.integrations.activity_logging.persist_activity_log", side_effect=RuntimeError("disk full")):
            data_entry._log_manual_entry("sales", "md", {})  # must not raise


class TestEntryEndpointsCallTheAuditLog(unittest.TestCase):
    """Each endpoint is called directly (plain function call, Pydantic
    model constructed in-process) — the real save/append function is
    mocked so no real Excel file is touched; only the audit-log call is
    asserted."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def test_sales_entry_logs_the_real_username(self):
        from routers.data_entry import SalesEntry, sales_entry

        with patch("utils.data_entry.add_sales_entry", return_value=True), \
             patch("routers.data_entry._log_manual_entry") as mock_log, \
             patch("services.cache.invalidate"):
            sales_entry(SalesEntry(date=date(2026, 10, 9), client_name="Acme Co", quantity=2, rate=500, username="desk1.user"))

        mock_log.assert_called_once()
        args, _ = mock_log.call_args
        self.assertEqual(args[0], "sales")
        self.assertEqual(args[1], "desk1.user")

    def test_billing_entry_logs_the_real_username(self):
        from routers.data_entry import BillingEntry, billing_entry

        with patch("utils.data_entry.add_billing_entry", return_value=True), \
             patch("routers.data_entry._log_manual_entry") as mock_log, \
             patch("services.cache.invalidate"):
            billing_entry(BillingEntry(
                date=date(2026, 10, 9), job_from=date(2026, 10, 1), job_to=date(2026, 10, 5),
                client_name="Acme Co", invoice_no="INV-1", amount=1000, username="desk3.user",
            ))

        mock_log.assert_called_once_with("billing", "desk3.user", {"client_name": "Acme Co", "invoice_no": "INV-1", "amount": 1000.0})

    def test_tender_entry_logs_the_real_username(self):
        from routers.data_entry import TenderEntry, tender_entry

        with patch("utils.data_entry.add_tender_entry", return_value=True), \
             patch("routers.data_entry._log_manual_entry") as mock_log, \
             patch("services.cache.invalidate"):
            tender_entry(TenderEntry(date=date(2026, 10, 9), client_name="Acme Co", tender_value=5000, username="desk2.user"))

        mock_log.assert_called_once()
        self.assertEqual(mock_log.call_args[0][1], "desk2.user")

    def test_stock_in_logs_the_real_username_without_touching_the_excel_row_shape(self):
        from routers.data_entry import StockInEntry, stock_in

        with patch("routers.data_entry.append_row_creating_file") as mock_append, \
             patch("routers.data_entry._log_manual_entry") as mock_log, \
             patch("services.cache.invalidate"):
            stock_in(StockInEntry(date=date(2026, 10, 9), product="Omega 77", qty_received=10, username="desk4.user"))

        mock_log.assert_called_once_with("stock_in", "desk4.user", {"product": "Omega 77", "qty_received": 10.0})
        # The audit log is a SEPARATE call — the row dict written to Excel
        # must never gain a "username" key (the shared Streamlit schema risk).
        written_row = mock_append.call_args[0][3]
        self.assertNotIn("username", written_row)

    def test_stock_dispatch_logs_the_real_username(self):
        from routers.data_entry import StockDispatchEntry, stock_dispatch

        with patch("routers.data_entry.append_row_creating_file") as mock_append, \
             patch("routers.data_entry._log_manual_entry") as mock_log, \
             patch("services.cache.invalidate"):
            stock_dispatch(StockDispatchEntry(date=date(2026, 10, 9), product="Omega 77", client_name="Acme Co", qty_dispatched=5, username="desk4.user"))

        mock_log.assert_called_once_with("stock_dispatch", "desk4.user", {"product": "Omega 77", "client_name": "Acme Co", "qty_dispatched": 5.0})
        self.assertNotIn("username", mock_append.call_args[0][3])

    def test_tender_submission_logs_the_real_username(self):
        from routers.data_entry import TenderSubmissionEntry, tender_submission

        with patch("routers.data_entry.append_row_creating_file") as mock_append, \
             patch("routers.data_entry._log_manual_entry") as mock_log, \
             patch("services.cache.invalidate"):
            tender_submission(TenderSubmissionEntry(
                submission_date=date(2026, 10, 9), client_name="Acme Co", deadline=date(2026, 10, 20), username="desk2.user",
            ))

        mock_log.assert_called_once()
        self.assertEqual(mock_log.call_args[0][1], "desk2.user")
        self.assertNotIn("username", mock_append.call_args[0][3])

    def test_no_username_provided_defaults_to_empty_string_never_crashes(self):
        from routers.data_entry import SalesEntry, sales_entry

        with patch("utils.data_entry.add_sales_entry", return_value=True), \
             patch("routers.data_entry._log_manual_entry") as mock_log, \
             patch("services.cache.invalidate"):
            sales_entry(SalesEntry(date=date(2026, 10, 9), client_name="Acme Co", quantity=1, rate=100))

        self.assertEqual(mock_log.call_args[0][1], "")


if __name__ == "__main__":
    unittest.main()
