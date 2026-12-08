"""MASTER TASK v3 — company-targeting fix.

Covers: utils/tally_company.py's shared helper directly, SVCURRENTCOMPANY
injection in BOTH connector modules (mocked HTTP — no real Tally call),
and the abort-with-no-writes guard in every sync entry point that writes
to the historical store. No test touches real data/tally_history/ or
data/agent_reports/ — every store is an isolated tmp_path instance, and
every ingestion-run's own activity-logging call is patched to a no-op
(same established convention as tests/test_phase27_tally_ingestion.py).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from utils.tally_company import (
    CompanyMismatchError,
    get_target_company,
    inject_current_company,
    verify_target_company,
)

# Every test in this file predates TALLY_COMPANIES (MASTER TASK v3,
# multi-company fix) and patches only TALLY_COMPANY — see tests/
# conftest.py's autouse fixture, which pops the real TALLY_COMPANIES out
# of os.environ for the duration of every test in this suite so that
# assumption still holds.


class TestGetTargetCompany(unittest.TestCase):
    def test_reads_configured_value(self):
        with patch.dict("os.environ", {"TALLY_COMPANY": "Acme Ltd"}, clear=False):
            self.assertEqual(get_target_company(), "Acme Ltd")

    def test_blank_is_none(self):
        with patch.dict("os.environ", {"TALLY_COMPANY": "   "}, clear=False):
            self.assertIsNone(get_target_company())

    def test_unset_is_none(self):
        with patch.dict("os.environ", {}, clear=False):
            import os
            os.environ.pop("TALLY_COMPANY", None)
            self.assertIsNone(get_target_company())


class TestInjectCurrentCompany(unittest.TestCase):
    def test_inserts_into_exportdata_requestdesc_shape(self):
        xml = (
            "<ENVELOPE><HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER>"
            "<BODY><EXPORTDATA><REQUESTDESC>"
            "<REPORTNAME>Bills Receivable</REPORTNAME>"
            "<STATICVARIABLES><SVTODATE>20261104</SVTODATE></STATICVARIABLES>"
            "</REQUESTDESC></EXPORTDATA></BODY></ENVELOPE>"
        )
        result = inject_current_company(xml, company="Permaweld Private Limited 2025-2026")
        self.assertIn("<SVCURRENTCOMPANY>Permaweld Private Limited 2025-2026</SVCURRENTCOMPANY>", result)
        # Inserted as the FIRST child, right after the opening tag.
        self.assertIn("<STATICVARIABLES><SVCURRENTCOMPANY>", result)

    def test_inserts_into_export_data_desc_tdl_shape(self):
        xml = (
            "<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>EXPORT</TALLYREQUEST>"
            "<TYPE>DATA</TYPE><ID>PermaweldMasterReport</ID></HEADER>"
            "<BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES>"
            "<TDL></TDL></DESC></BODY></ENVELOPE>"
        )
        result = inject_current_company(xml, company="Acme Ltd")
        self.assertIn("<SVCURRENTCOMPANY>Acme Ltd</SVCURRENTCOMPANY>", result)

    def test_escapes_special_characters(self):
        xml = "<ENVELOPE><STATICVARIABLES></STATICVARIABLES></ENVELOPE>"
        result = inject_current_company(xml, company="A & B <Pvt> Ltd")
        self.assertIn("A &amp; B &lt;Pvt&gt; Ltd", result)
        self.assertNotIn("<Pvt>", result)

    def test_no_company_configured_returns_unchanged(self):
        xml = "<ENVELOPE><STATICVARIABLES></STATICVARIABLES></ENVELOPE>"
        with patch.dict("os.environ", {}, clear=False):
            import os
            os.environ.pop("TALLY_COMPANY", None)
            self.assertEqual(inject_current_company(xml, company=None), xml)

    def test_no_staticvariables_block_returns_unchanged(self):
        xml = "<ENVELOPE><SOMETHINGELSE/></ENVELOPE>"
        result = inject_current_company(xml, company="Acme Ltd")
        self.assertEqual(result, xml)

    def test_only_one_staticvariables_block_gets_one_injection(self):
        xml = "<ENVELOPE><STATICVARIABLES></STATICVARIABLES><STATICVARIABLES></STATICVARIABLES></ENVELOPE>"
        result = inject_current_company(xml, company="Acme Ltd")
        self.assertEqual(result.count("SVCURRENTCOMPANY"), 2)  # one open + one close tag, from a SINGLE injection

    def test_uses_configured_company_when_none_passed(self):
        with patch.dict("os.environ", {"TALLY_COMPANY": "Configured Co"}, clear=False):
            xml = "<ENVELOPE><STATICVARIABLES></STATICVARIABLES></ENVELOPE>"
            result = inject_current_company(xml)
            self.assertIn("Configured Co", result)


class TestVerifyTargetCompany(unittest.TestCase):
    def test_matching_company_returns_actual_name(self):
        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False):
            result = verify_target_company(lambda: "Permaweld Private Limited 2025-2026")
            self.assertEqual(result, "Permaweld Private Limited 2025-2026")

    def test_matching_is_whitespace_and_case_insensitive(self):
        # Updated 2026-12-08. Matching is still whitespace- and
        # case-insensitive; what changed is the RETURN value. It used to
        # echo back whatever string Tally answered with, including its
        # sloppy spacing — and callers record that as `source_company`
        # on every ingested record. Two runs whose answers differed only
        # in whitespace would therefore file the same company's data
        # under two different names and split one FY's history.
        #
        # It now returns the CONFIGURED name, which is stable. The same
        # change is what lets a restored company ("... (Schedule
        # Backup)") keep one continuous history — see
        # tests/test_tally_company_restore_rename.py.
        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False):
            result = verify_target_company(lambda: "  permaweld   private limited 2025-2026 ")
            self.assertEqual(result, "Permaweld Private Limited 2025-2026")

    def test_mismatched_company_raises(self):
        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False):
            with self.assertRaises(CompanyMismatchError) as ctx:
                verify_target_company(lambda: "Permaweld Private Limited (from 1-Apr-24)")
            self.assertEqual(ctx.exception.configured, "Permaweld Private Limited 2025-2026")
            self.assertEqual(ctx.exception.actual, "Permaweld Private Limited (from 1-Apr-24)")

    def test_no_company_open_raises(self):
        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False):
            with self.assertRaises(CompanyMismatchError) as ctx:
                verify_target_company(lambda: None)
            self.assertIsNone(ctx.exception.actual)

    def test_fetch_failure_raises_mismatch_not_the_original_exception(self):
        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False):
            def boom():
                raise RuntimeError("connection refused")
            with self.assertRaises(CompanyMismatchError):
                verify_target_company(boom)

    def test_unconfigured_target_raises_before_calling_fetch(self):
        with patch.dict("os.environ", {}, clear=False):
            import os
            os.environ.pop("TALLY_COMPANY", None)
            called = []
            with self.assertRaises(CompanyMismatchError) as ctx:
                verify_target_company(lambda: called.append(1) or "anything")
            self.assertEqual(called, [])  # never even asked Tally
            self.assertIsNone(ctx.exception.configured)


class TestConnectorsInjectCompanyIntoEveryRequest(unittest.TestCase):
    """Mocked Tally only — no real network call."""

    def test_tally_connector_send_raw_injects_company(self):
        import utils.tally_connector as tc

        captured = {}

        class FakeResponse:
            status_code = 200
            text = "<ENVELOPE></ENVELOPE>"
            encoding = "utf-8"

        def fake_post(url, data=None, headers=None, timeout=None):
            captured["xml"] = data.decode("utf-8")
            return FakeResponse()

        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False), \
             patch.object(tc.requests, "post", side_effect=fake_post):
            tc._send_raw("<ENVELOPE><STATICVARIABLES></STATICVARIABLES></ENVELOPE>")

        self.assertIn("<SVCURRENTCOMPANY>Permaweld Private Limited 2025-2026</SVCURRENTCOMPANY>", captured["xml"])

    def test_tally_mcp_post_xml_injects_company(self):
        import tally_mcp

        captured = {}

        class FakeResponse:
            text = "<ENVELOPE></ENVELOPE>"
            encoding = "utf-8"

        def fake_post(url, data=None, headers=None, timeout=None):
            captured["xml"] = data.decode("utf-8")
            return FakeResponse()

        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False), \
             patch.object(tally_mcp.requests, "post", side_effect=fake_post):
            tally_mcp._post_xml("<ENVELOPE><STATICVARIABLES></STATICVARIABLES></ENVELOPE>")

        self.assertIn("<SVCURRENTCOMPANY>Permaweld Private Limited 2025-2026</SVCURRENTCOMPANY>", captured["xml"])


class TestGetCompanyNameNeverInjectsCompany(unittest.TestCase):
    """MASTER TASK v3 — company-targeting fix, follow-up. get_company_name()
    is the one request in this module that must never be scoped by
    <SVCURRENTCOMPANY>: its entire job is to report the truth of what's
    actually open, independent of what TALLY_COMPANY configures.

    Real incident this fixes (confirmed live): when the configured
    company didn't match the one actually open, injecting
    SVCURRENTCOMPANY into this specific request made Tally reject the
    WHOLE request with <LINEERROR>Could not set 'SVCurrentCompany' to
    '...'</LINEERROR> instead of returning the company-name report, and
    the old code collapsed that straight to "Unknown Company" — masking
    the real answer and making verify_target_company()'s own mismatch
    message useless ("Tally answered 'Unknown Company'" instead of
    naming the real open company)."""

    def test_sends_without_svcurrentcompany_even_when_a_company_is_configured(self):
        import utils.tally_connector as tc

        captured = {}

        class FakeResponse:
            text = "<ENVELOPE><PERMAWELDCOMPANYNAMEFIELD>Real Open Co</PERMAWELDCOMPANYNAMEFIELD></ENVELOPE>"
            encoding = "utf-8"

        def fake_post(url, data=None, headers=None, timeout=None):
            captured["xml"] = data.decode("utf-8")
            return FakeResponse()

        with patch.dict("os.environ", {"TALLY_COMPANY": "Configured Co"}, clear=False), \
             patch.object(tc.requests, "post", side_effect=fake_post):
            name = tc.get_company_name()

        self.assertNotIn("SVCURRENTCOMPANY", captured["xml"])
        self.assertEqual(name, "Real Open Co")

    def test_reports_the_real_open_company_even_on_a_lineerror_from_a_stale_caller(self):
        """Simulates exactly the real incident: even if Tally WOULD have
        rejected a company-scoped request, get_company_name() never sends
        one, so it never hits that LINEERROR path at all — it always gets
        and returns the real report data."""
        import utils.tally_connector as tc

        class FakeResponse:
            text = "<ENVELOPE><PERMAWELDCOMPANYNAMEFIELD>Permaweld Private Limited (from 1-Apr-24)</PERMAWELDCOMPANYNAMEFIELD></ENVELOPE>"
            encoding = "utf-8"

        with patch.dict("os.environ", {"TALLY_COMPANY": "Some Wrong Company Name"}, clear=False), \
             patch.object(tc.requests, "post", return_value=FakeResponse()):
            name = tc.get_company_name()

        self.assertEqual(name, "Permaweld Private Limited (from 1-Apr-24)")

    def test_mismatch_error_names_the_real_open_company_not_unknown(self):
        """verify_target_company()'s own error message must name the
        true open company — the whole point of fixing get_company_name()
        not to mask it."""
        import utils.tally_connector as tc

        class FakeResponse:
            text = "<ENVELOPE><PERMAWELDCOMPANYNAMEFIELD>Permaweld Private Limited (from 1-Apr-24)</PERMAWELDCOMPANYNAMEFIELD></ENVELOPE>"
            encoding = "utf-8"

        with patch.dict("os.environ", {"TALLY_COMPANY": "Some Wrong Company Name"}, clear=False), \
             patch.object(tc.requests, "post", return_value=FakeResponse()):
            with self.assertRaises(CompanyMismatchError) as ctx:
                verify_target_company(tc.get_company_name)

        self.assertEqual(ctx.exception.actual, "Permaweld Private Limited (from 1-Apr-24)")
        self.assertNotIn("Unknown Company", str(ctx.exception))

    def test_still_returns_unknown_company_on_a_genuine_lineerror(self):
        """A LINEERROR unrelated to company-scoping (e.g. this TDL report
        itself failing) still falls back to "Unknown Company" — this
        fix only removes the SELF-INFLICTED LINEERROR, not genuine
        error handling."""
        import utils.tally_connector as tc

        class FakeResponse:
            text = "<ENVELOPE><LINEERROR>Some other real Tally error</LINEERROR></ENVELOPE>"
            encoding = "utf-8"

        with patch.object(tc.requests, "post", return_value=FakeResponse()):
            name = tc.get_company_name()

        self.assertEqual(name, "Unknown Company")


class TestIngestionAbortsOnCompanyMismatch(unittest.TestCase):
    """run_ingestion() — the abort-with-no-writes guard."""

    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

        from agent_core.customer_identity.store import CustomerIdentityStore
        from agent_core.tally_history.store import TallyHistoricalStore

        self._store = TallyHistoricalStore(store_dir=self._tmp.name)
        self._identity_store = CustomerIdentityStore(store_dir=self._tmp.name, store_file="identity.json")

        p1 = patch("agent_core.tally_history.ingestion.get_tally_historical_store", return_value=self._store)
        p1.start(); self.addCleanup(p1.stop)
        p2 = patch("agent_core.customer_identity.service.get_customer_identity_store", return_value=self._identity_store)
        p2.start(); self.addCleanup(p2.stop)

        from agent_core.tally_history.sync_cursor import SyncCursorStore
        self._cursor_store = SyncCursorStore(store_dir=self._tmp.name, store_file="sync_cursors.json")
        p3 = patch("agent_core.tally_history.ingestion.get_sync_cursor_store", return_value=self._cursor_store)
        p3.start(); self.addCleanup(p3.stop)

        p4 = patch("agent_core.tally_history.ingestion._log_ingestion_run")
        self._log_mock = p4.start()
        self.addCleanup(p4.stop)

    def test_mismatch_aborts_with_no_writes_and_is_logged(self):
        from agent_core.tally_history.ingestion import run_ingestion

        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited (from 1-Apr-24)"):
            result = run_ingestion()

        self.assertEqual(result["status"], "COMPANY_MISMATCH")
        self.assertEqual(result["configured_company"], "Permaweld Private Limited 2025-2026")
        self.assertEqual(result["actual_company"], "Permaweld Private Limited (from 1-Apr-24)")
        self.assertEqual(self._store.count(), 0)  # nothing written
        self.assertTrue(self._log_mock.called)  # unlike TALLY_UNAVAILABLE, this IS logged

    def test_matching_company_proceeds_and_records_source_company(self):
        import pandas as pd
        from agent_core.tally_history.ingestion import run_ingestion

        sales_df = pd.DataFrame([
            {"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0},
        ])
        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited 2025-2026"), \
             patch("utils.tally_connector.fetch_sales_live", return_value=sales_df), \
             patch("utils.tally_connector.fetch_purchases_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_stock_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_outstanding_live", return_value=pd.DataFrame()), \
             patch("agent_core.customer_identity.service.resolve_or_create_canonical_customer", return_value={"canonical_customer_id": None}):
            result = run_ingestion(from_date="20260401", to_date="20260401")

        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["source_company"], "Permaweld Private Limited 2025-2026")
        self.assertEqual(self._store.count("sales"), 1)
        stored = self._store.list_all("sales")[0]["data"]
        self.assertEqual(stored["source_company"], "Permaweld Private Limited 2025-2026")

    def test_no_company_configured_aborts_with_no_writes(self):
        from agent_core.tally_history.ingestion import run_ingestion

        with patch.dict("os.environ", {}, clear=False):
            import os
            os.environ.pop("TALLY_COMPANY", None)
            with patch("utils.tally_connector.is_tally_running", return_value=True):
                result = run_ingestion()

        self.assertEqual(result["status"], "COMPANY_MISMATCH")
        self.assertIsNone(result["configured_company"])
        self.assertEqual(self._store.count(), 0)


class TestDetailIngestionAbortsOnCompanyMismatch(unittest.TestCase):
    """run_detail_ingestion() / run_scheduled_ingestion() — same guard."""

    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

        from agent_core.tally_history.store import TallyHistoricalStore
        self._store = TallyHistoricalStore(store_dir=self._tmp.name)
        p1 = patch("agent_core.tally_history.store.get_tally_historical_store", return_value=self._store)
        p1.start(); self.addCleanup(p1.stop)

        from agent_core.tally_history.sync_cursor import SyncCursorStore
        self._cursor_store = SyncCursorStore(store_dir=self._tmp.name, store_file="sync_cursors.json")
        p2 = patch("agent_core.tally_history.sync_cursor.get_sync_cursor_store", return_value=self._cursor_store)
        p2.start(); self.addCleanup(p2.stop)

        p3 = patch("agent_core.tally_history.ingestion._log_ingestion_run")
        p3.start(); self.addCleanup(p3.stop)
        p4 = patch("agent_core.tally_history.voucher_detail_ingestion._log_ingestion_run")
        self._log_mock = p4.start()
        self.addCleanup(p4.stop)

    def test_run_detail_ingestion_mismatch_aborts_with_no_writes(self):
        from agent_core.tally_history.voucher_detail_ingestion import run_detail_ingestion

        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited (from 1-Apr-24)"):
            result = run_detail_ingestion()

        self.assertEqual(result["status"], "COMPANY_MISMATCH")
        self.assertEqual(self._store.count(), 0)
        self.assertTrue(self._log_mock.called)

    def test_run_scheduled_ingestion_surfaces_company_mismatch_not_masked_as_partial_error(self):
        from agent_core.tally_history.voucher_detail_ingestion import run_scheduled_ingestion

        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited (from 1-Apr-24)"):
            result = run_scheduled_ingestion()

        self.assertEqual(result["status"], "COMPANY_MISMATCH")
        self.assertEqual(result["summary"]["status"], "COMPANY_MISMATCH")
        self.assertEqual(result["detail"]["status"], "COMPANY_MISMATCH")
        self.assertEqual(self._store.count(), 0)


class TestMasterSyncAbortsOnCompanyMismatch(unittest.TestCase):
    """run_master_sync() / run_stock_and_outstanding_sync() — same guard."""

    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

        from agent_core.tally_history.store import TallyHistoricalStore
        self._store = TallyHistoricalStore(store_dir=self._tmp.name)
        p1 = patch("agent_core.tally_history.store.get_tally_historical_store", return_value=self._store)
        p1.start(); self.addCleanup(p1.stop)

        p2 = patch("agent_core.tally_history.ingestion._log_ingestion_run")
        self._log_mock = p2.start()
        self.addCleanup(p2.stop)

    def test_run_master_sync_mismatch_aborts_with_no_writes_and_is_logged(self):
        from agent_core.tally_history.master_sync import run_master_sync

        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited (from 1-Apr-24)"):
            result = run_master_sync()

        self.assertEqual(result["status"], "COMPANY_MISMATCH")
        self.assertEqual(self._store.count(), 0)
        self.assertTrue(self._log_mock.called)

    def test_run_stock_and_outstanding_sync_mismatch_aborts_with_no_writes(self):
        from agent_core.tally_history.master_sync import run_stock_and_outstanding_sync

        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited (from 1-Apr-24)"):
            result = run_stock_and_outstanding_sync()

        self.assertEqual(result["status"], "COMPANY_MISMATCH")
        self.assertEqual(self._store.count(), 0)

    def test_run_master_sync_matching_company_proceeds_and_records_source_company(self):
        from agent_core.tally_history.master_sync import run_master_sync

        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited 2025-2026"), \
             patch("utils.tally_connector.fetch_companies_live", return_value=[{"name": "Permaweld Private Limited 2025-2026", "starting_from": "1-Apr-25"}]), \
             patch("utils.tally_connector.fetch_groups_live", return_value=[]), \
             patch("utils.tally_connector.fetch_voucher_types_live", return_value=[]), \
             patch("utils.tally_connector.fetch_stock_groups_live", return_value=[]), \
             patch("utils.tally_connector.fetch_stock_categories_live", return_value=[]), \
             patch("utils.tally_connector.fetch_units_live", return_value=[]), \
             patch("utils.tally_connector.fetch_godowns_live", return_value=[]), \
             patch("utils.tally_connector.fetch_cost_centres_live", return_value=[]), \
             patch("utils.tally_connector.fetch_cost_categories_live", return_value=[]), \
             patch("utils.tally_connector.fetch_currencies_live", return_value=[]), \
             patch("utils.tally_connector.fetch_tax_units_live", return_value=[]), \
             patch("utils.tally_connector.fetch_ledger_masters_live", return_value=[{"name": "Acme", "parent": "Sundry Debtors"}]), \
             patch("utils.tally_connector.fetch_stock_item_masters_live", return_value=[]):
            result = run_master_sync()

        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["source_company"], "Permaweld Private Limited 2025-2026")
        stored = self._store.list_all("ledger_master")[0]["data"]
        self.assertEqual(stored["source_company"], "Permaweld Private Limited 2025-2026")


class TestIngestionNonDefaultCompanyOpen(unittest.TestCase):
    """Real bug fix, 2026-12-06 — a genuinely-open, configured-but-not-
    DEFAULT company must still fetch real data (never a silent zero-record
    "OK") and must surface a loud, logged warning rather than finishing
    quietly. TALLY_COMPANIES lists two companies; Tally answers as the
    FIRST (non-default/non-last) one."""

    TWO_COMPANIES = (
        '[{"name": "Permaweld Private Limited 2025-2026"}, '
        '{"name": "Permaweld Private Limited 2026-27"}]'
    )

    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

        from agent_core.customer_identity.store import CustomerIdentityStore
        from agent_core.tally_history.store import TallyHistoricalStore

        self._store = TallyHistoricalStore(store_dir=self._tmp.name)
        self._identity_store = CustomerIdentityStore(store_dir=self._tmp.name, store_file="identity.json")

        p1 = patch("agent_core.tally_history.ingestion.get_tally_historical_store", return_value=self._store)
        p1.start(); self.addCleanup(p1.stop)
        p1b = patch("agent_core.tally_history.store.get_tally_historical_store", return_value=self._store)
        p1b.start(); self.addCleanup(p1b.stop)
        p2 = patch("agent_core.customer_identity.service.get_customer_identity_store", return_value=self._identity_store)
        p2.start(); self.addCleanup(p2.stop)

        from agent_core.tally_history.sync_cursor import SyncCursorStore
        self._cursor_store = SyncCursorStore(store_dir=self._tmp.name, store_file="sync_cursors.json")
        p3 = patch("agent_core.tally_history.ingestion.get_sync_cursor_store", return_value=self._cursor_store)
        p3.start(); self.addCleanup(p3.stop)

        p4 = patch("agent_core.tally_history.ingestion._log_ingestion_run")
        self._log_mock = p4.start()
        self.addCleanup(p4.stop)

    def test_run_ingestion_fetches_real_data_and_warns_for_non_default_company(self):
        import pandas as pd
        from agent_core.tally_history.ingestion import run_ingestion

        sales_df = pd.DataFrame([
            {"date": "2026-04-01", "voucher_no": "S-1", "party": "Acme", "vch_type": "Sales", "amount": 1000.0},
        ])
        with patch.dict("os.environ", {"TALLY_COMPANIES": self.TWO_COMPANIES}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited 2025-2026"), \
             patch("utils.tally_connector.fetch_sales_live", return_value=sales_df), \
             patch("utils.tally_connector.fetch_purchases_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_stock_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_outstanding_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_payables_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_receipts_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_payments_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_journal_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_contra_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_sales_returns_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_purchase_returns_live", return_value=pd.DataFrame()), \
             patch("agent_core.customer_identity.service.resolve_or_create_canonical_customer", return_value={"canonical_customer_id": None}):
            result = run_ingestion(from_date="20260401", to_date="20260401")

        # Not a silent "OK with zero records" — real data was captured.
        self.assertEqual(result["status"], "PARTIAL_ERROR")
        self.assertEqual(result["source_company"], "Permaweld Private Limited 2025-2026")
        self.assertEqual(result["records_added"], 1)
        self.assertEqual(self._store.count("sales"), 1)
        self.assertTrue(any(e.startswith("NON_DEFAULT_COMPANY_OPEN:") for e in result["errors"]))
        self.assertTrue(self._log_mock.called)

    def test_run_ingestion_default_company_open_has_no_warning(self):
        import pandas as pd
        from agent_core.tally_history.ingestion import run_ingestion

        with patch.dict("os.environ", {"TALLY_COMPANIES": self.TWO_COMPANIES}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited 2026-27"), \
             patch("utils.tally_connector.fetch_sales_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_purchases_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_stock_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_outstanding_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_payables_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_receipts_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_payments_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_journal_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_contra_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_sales_returns_live", return_value=pd.DataFrame()), \
             patch("utils.tally_connector.fetch_purchase_returns_live", return_value=pd.DataFrame()):
            result = run_ingestion(from_date="20260401", to_date="20260401")

        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["errors"], [])


class TestMasterSyncNonDefaultCompanyOpen(unittest.TestCase):
    """Same real-bug coverage as TestIngestionNonDefaultCompanyOpen, for
    run_master_sync() / run_stock_and_outstanding_sync()."""

    TWO_COMPANIES = TestIngestionNonDefaultCompanyOpen.TWO_COMPANIES

    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

        from agent_core.tally_history.store import TallyHistoricalStore
        self._store = TallyHistoricalStore(store_dir=self._tmp.name)
        p1 = patch("agent_core.tally_history.master_sync.get_tally_historical_store", return_value=self._store)
        p1.start(); self.addCleanup(p1.stop)

        p2 = patch("agent_core.tally_history.ingestion._log_ingestion_run")
        self._log_mock = p2.start()
        self.addCleanup(p2.stop)

    def test_run_master_sync_fetches_real_data_and_warns_for_non_default_company(self):
        from agent_core.tally_history.master_sync import run_master_sync

        with patch.dict("os.environ", {"TALLY_COMPANIES": self.TWO_COMPANIES}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited 2025-2026"), \
             patch("utils.tally_connector.fetch_companies_live", return_value=[{"name": "Permaweld Private Limited 2025-2026", "starting_from": "1-Apr-25"}]), \
             patch("utils.tally_connector.fetch_groups_live", return_value=[]), \
             patch("utils.tally_connector.fetch_voucher_types_live", return_value=[]), \
             patch("utils.tally_connector.fetch_stock_groups_live", return_value=[]), \
             patch("utils.tally_connector.fetch_stock_categories_live", return_value=[]), \
             patch("utils.tally_connector.fetch_units_live", return_value=[]), \
             patch("utils.tally_connector.fetch_godowns_live", return_value=[]), \
             patch("utils.tally_connector.fetch_cost_centres_live", return_value=[]), \
             patch("utils.tally_connector.fetch_cost_categories_live", return_value=[]), \
             patch("utils.tally_connector.fetch_currencies_live", return_value=[]), \
             patch("utils.tally_connector.fetch_tax_units_live", return_value=[]), \
             patch("utils.tally_connector.fetch_ledger_masters_live", return_value=[{"name": "Acme", "parent": "Sundry Debtors"}]), \
             patch("utils.tally_connector.fetch_stock_item_masters_live", return_value=[]):
            result = run_master_sync()

        self.assertEqual(result["status"], "PARTIAL_ERROR")
        self.assertEqual(result["source_company"], "Permaweld Private Limited 2025-2026")
        self.assertEqual(self._store.count("ledger_master"), 1)  # real data fetched, not zero
        self.assertTrue(any(e.startswith("NON_DEFAULT_COMPANY_OPEN:") for e in result["errors"]))

    def test_run_stock_and_outstanding_sync_fetches_real_data_and_warns_for_non_default_company(self):
        from agent_core.tally_history.master_sync import run_stock_and_outstanding_sync

        with patch.dict("os.environ", {"TALLY_COMPANIES": self.TWO_COMPANIES}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited 2025-2026"), \
             patch("utils.tally_connector.fetch_stock_item_current_balances_live", return_value=[{"name": "Widget", "closing_qty": 5}]), \
             patch("utils.tally_connector.fetch_ledger_masters_live", return_value=[]), \
             patch("utils.tally_connector.fetch_groups_live", return_value=[]):
            result = run_stock_and_outstanding_sync()

        self.assertEqual(result["status"], "PARTIAL_ERROR")
        self.assertEqual(result["source_company"], "Permaweld Private Limited 2025-2026")
        self.assertEqual(self._store.count("stock_item_current"), 1)  # real data fetched, not zero
        self.assertTrue(any(e.startswith("NON_DEFAULT_COMPANY_OPEN:") for e in result["errors"]))


class TestDataAccuracyTallyConnectionCheck(unittest.TestCase):
    """agent_core.data_accuracy.service.check_tally_connection()."""

    def test_reports_ok_when_matched(self):
        from agent_core.data_accuracy.service import check_tally_connection

        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited 2025-2026"):
            result = check_tally_connection()

        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["actual_company"], "Permaweld Private Limited 2025-2026")

    def test_reports_company_mismatch(self):
        from agent_core.data_accuracy.service import check_tally_connection

        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited (from 1-Apr-24)"):
            result = check_tally_connection()

        self.assertEqual(result["status"], "COMPANY_MISMATCH")
        self.assertEqual(result["configured_company"], "Permaweld Private Limited 2025-2026")
        self.assertEqual(result["actual_company"], "Permaweld Private Limited (from 1-Apr-24)")

    def test_reports_tally_unavailable(self):
        from agent_core.data_accuracy.service import check_tally_connection

        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=False):
            result = check_tally_connection()

        self.assertEqual(result["status"], "TALLY_UNAVAILABLE")

    def test_reports_non_default_company_open(self):
        """Real bug fix, 2026-12-06 — a genuinely-open but non-default
        configured company must never be reported as plain "OK" with no
        explanation."""
        from agent_core.data_accuracy.service import check_tally_connection

        two_companies = (
            '[{"name": "Permaweld Private Limited 2025-2026"}, '
            '{"name": "Permaweld Private Limited 2026-27"}]'
        )
        with patch.dict("os.environ", {"TALLY_COMPANIES": two_companies}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited 2025-2026"):
            result = check_tally_connection()

        self.assertEqual(result["status"], "NON_DEFAULT_COMPANY_OPEN")
        self.assertEqual(result["configured_company"], "Permaweld Private Limited 2026-27")
        self.assertEqual(result["actual_company"], "Permaweld Private Limited 2025-2026")
        self.assertIn("NON_DEFAULT_COMPANY_OPEN:", result["message"])

    def test_non_default_company_open_becomes_a_high_finding_in_the_combined_report(self):
        import pandas as pd
        from agent_core.data_accuracy import service as data_accuracy

        two_companies = (
            '[{"name": "Permaweld Private Limited 2025-2026"}, '
            '{"name": "Permaweld Private Limited 2026-27"}]'
        )
        with patch.dict("os.environ", {"TALLY_COMPANIES": two_companies}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited 2025-2026"), \
             patch("utils.sales_loader.load_all_years", return_value=pd.DataFrame()), \
             patch("smart_accounts.load_outstanding", return_value=pd.DataFrame()), \
             patch("utils.stock_loader.get_combined_stock_df", return_value=pd.DataFrame()), \
             patch("agent_core.data_accuracy.service.SALES_INVOICES_PATH", r"C:\does\not\exist.json"), \
             patch("agent_core.data_accuracy.service.STOCK_TRANSACTIONS_PATH", r"C:\does\not\exist2.json"):
            result = data_accuracy.run_data_accuracy_check()

        findings = [f for f in result.findings if f["type"] == "tally_non_default_company_open"]
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["severity"], "high")

    def test_company_mismatch_becomes_a_critical_finding_in_the_combined_report(self):
        import pandas as pd
        from agent_core.data_accuracy import service as data_accuracy

        with patch.dict("os.environ", {"TALLY_COMPANY": "Permaweld Private Limited 2025-2026"}, clear=False), \
             patch("utils.tally_connector.is_tally_running", return_value=True), \
             patch("utils.tally_connector.get_company_name", return_value="Permaweld Private Limited (from 1-Apr-24)"), \
             patch("utils.sales_loader.load_all_years", return_value=pd.DataFrame()), \
             patch("smart_accounts.load_outstanding", return_value=pd.DataFrame()), \
             patch("utils.stock_loader.get_combined_stock_df", return_value=pd.DataFrame()), \
             patch("agent_core.data_accuracy.service.SALES_INVOICES_PATH", r"C:\does\not\exist.json"), \
             patch("agent_core.data_accuracy.service.STOCK_TRANSACTIONS_PATH", r"C:\does\not\exist2.json"):
            result = data_accuracy.run_data_accuracy_check()

        critical = [f for f in result.findings if f["type"] == "tally_wrong_company_open"]
        self.assertEqual(len(critical), 1)
        self.assertEqual(critical[0]["severity"], "critical")
        self.assertEqual(result.risk_level.value, "critical")


if __name__ == "__main__":
    unittest.main()
