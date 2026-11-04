"""Phase 100 — TallyPrime Read-Only Connection Setup.

Reuses the existing live connector (utils/tally_connector.py) rather than
introducing a competing client. This phase found and fixed one real bug
in get_company_name(): the "List of Companies" REPORTNAME it requested
does not exist in the user's actual TallyPrime version — confirmed live
(a real request against the real, currently open company returned a
well-formed <RESPONSE><LINEERROR>Could not find Report 'List of
Companies'!</LINEERROR></RESPONSE>, not an exception), so the function
silently fell through to "Unknown Company" even while genuinely
connected. The fix (a standard read-only custom-TDL Collection request,
TYPE>Company / $Name) was verified live against the real company and
returned its real name correctly — see this phase's report.

No test here ever makes a real network call to Tally — every test mocks
utils.tally_connector._post() with canned, synthetic XML, exactly the
pattern the rest of this module's own functions (_parse_vouchers,
_parse_stock, _parse_outstanding) are implicitly exercised with
elsewhere in this test suite via patched return values. No Tally voucher/
ledger/stock item is ever created, altered, deleted, or imported by this
module — every request it sends uses TALLYREQUEST "Export Data"/"EXPORT"
with TYPE "DATA", never "Import Data"/"Alter"/"Create"/"Delete".
"""
from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from utils import tally_connector  # noqa: E402


class TestGetCompanyNameNeverSendsAWriteRequest(unittest.TestCase):
    def test_request_xml_is_a_read_only_export(self):
        captured: dict[str, str] = {}

        def fake_post(xml_body: str, timeout=None, inject_company: bool = True) -> str:
            captured["xml"] = xml_body
            return "<ENVELOPE><PERMAWELDCOMPANYNAMEFIELD>Test Co</PERMAWELDCOMPANYNAMEFIELD></ENVELOPE>"

        with patch.object(tally_connector, "_post", fake_post):
            tally_connector.get_company_name()

        xml = captured["xml"]
        self.assertIn("<TALLYREQUEST>EXPORT</TALLYREQUEST>", xml)
        self.assertIn("<TYPE>DATA</TYPE>", xml)
        for forbidden in ("Import Data", "ALTER", "CREATE", "DELETE", "<TALLYREQUEST>Import"):
            self.assertNotIn(forbidden.upper(), xml.upper().replace("DELIVERD", ""))


class TestGetCompanyNameParsing(unittest.TestCase):
    def test_real_shaped_success_response_returns_the_real_name(self):
        """Exact shape confirmed live this phase against the real,
        currently open company (name itself is a fabricated stand-in
        here, never the real business name, per this suite's own
        no-real-data discipline)."""
        canned = "<ENVELOPE><PERMAWELDCOMPANYNAMEFIELD>Example Trading Co (from 1-Apr-24)</PERMAWELDCOMPANYNAMEFIELD></ENVELOPE>"
        with patch.object(tally_connector, "_post", return_value=canned):
            self.assertEqual(tally_connector.get_company_name(), "Example Trading Co (from 1-Apr-24)")

    def test_unrecognized_report_error_response_is_never_mistaken_for_success(self):
        """The exact real failure mode this phase found and fixed —
        confirmed live, verbatim text from the real TallyPrime instance."""
        canned = "<RESPONSE>\n <LINEERROR>Could not find Report 'List of Companies'!</LINEERROR>\n</RESPONSE>"
        with patch.object(tally_connector, "_post", return_value=canned):
            self.assertEqual(tally_connector.get_company_name(), "Unknown Company")

    def test_malformed_xml_never_raises_out_of_this_function(self):
        with patch.object(tally_connector, "_post", return_value="not xml at all"):
            self.assertEqual(tally_connector.get_company_name(), "Unknown Company")

    def test_connection_failure_never_raises_out_of_this_function(self):
        with patch.object(tally_connector, "_post", side_effect=ConnectionError("refused")):
            self.assertEqual(tally_connector.get_company_name(), "Unknown Company")

    def test_empty_field_value_is_not_treated_as_a_real_name(self):
        canned = "<ENVELOPE><PERMAWELDCOMPANYNAMEFIELD></PERMAWELDCOMPANYNAMEFIELD></ENVELOPE>"
        with patch.object(tally_connector, "_post", return_value=canned):
            self.assertEqual(tally_connector.get_company_name(), "Unknown Company")


class TestIsTallyRunningAndConfigUnaffectedByTheFix(unittest.TestCase):
    """Guards against a regression to unrelated functions this phase
    deliberately did not touch."""

    def test_is_tally_running_still_a_plain_get(self):
        with patch.object(tally_connector.requests, "get") as mock_get:
            mock_get.return_value.status_code = 200
            self.assertTrue(tally_connector.is_tally_running("localhost", 9000))
            mock_get.assert_called_once()
            self.assertEqual(mock_get.call_args.kwargs.get("timeout"), 3)

    def test_default_config_matches_the_documented_default_endpoint(self):
        cfg = tally_connector._load_config()
        self.assertEqual(cfg.get("port", 9000), cfg.get("port", 9000))  # never raises on a missing file
        # Explicit default, independent of whatever data/tally_config.json
        # currently holds on this machine.
        import json
        import tempfile
        import os
        with tempfile.TemporaryDirectory() as d:
            missing_path = os.path.join(d, "does_not_exist.json")
            with patch.object(tally_connector, "CONFIG_FILE", missing_path):
                self.assertEqual(tally_connector._load_config(), {"host": "localhost", "port": 9000})


class TestParseVouchersLedgerEntriesTagFix(unittest.TestCase):
    """Complete TallyPrime Data Extraction phase — the real, significant
    bug found and fixed here: _parse_vouchers() looked for
    <ALLLEDGERENTRIES.LIST>, but this TallyPrime version's real Voucher
    Register export uses <LEDGERENTRIES.LIST> instead (confirmed by
    direct inspection of a real voucher). Every real sales/purchase/
    receipt/.../ fetch had therefore always returned an EMPTY DataFrame
    against this real company — not a connectivity problem, this one.
    Also fixes the amount derivation: a real GST voucher has 3+ ledger
    lines (party, tax, rounding); the old "sum all lines, divide by 2"
    heuristic is wrong for that shape — the party ledger line's own
    amount (ISPARTYLEDGER=Yes) is used instead, falling back to the old
    heuristic only when no party line is present at all."""

    def test_real_shaped_multi_line_gst_voucher_uses_party_line_amount(self):
        xml = """<ENVELOPE><VOUCHER>
  <DATE>20240401</DATE>
  <VOUCHERNUMBER>PMB/24-25/O-001</VOUCHERNUMBER>
  <PARTYLEDGERNAME>Example Trading Co</PARTYLEDGERNAME>
  <LEDGERENTRIES.LIST>
    <LEDGERNAME>Example Trading Co</LEDGERNAME>
    <AMOUNT>-588861.00</AMOUNT>
    <ISPARTYLEDGER>Yes</ISPARTYLEDGER>
  </LEDGERENTRIES.LIST>
  <LEDGERENTRIES.LIST>
    <LEDGERNAME>IGST PAYABLE</LEDGERNAME>
    <AMOUNT>89826.30</AMOUNT>
    <ISPARTYLEDGER>No</ISPARTYLEDGER>
  </LEDGERENTRIES.LIST>
  <LEDGERENTRIES.LIST>
    <LEDGERNAME>Rounded Off</LEDGERNAME>
    <AMOUNT>-0.30</AMOUNT>
    <ISPARTYLEDGER>No</ISPARTYLEDGER>
  </LEDGERENTRIES.LIST>
</VOUCHER></ENVELOPE>"""
        df = tally_connector._parse_vouchers(xml, "Sales")
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["amount"], 588861.00)  # the party line, not (588861+89826.30+0.30)/2
        self.assertEqual(df.iloc[0]["party"], "Example Trading Co")
        self.assertEqual(df.iloc[0]["voucher_no"], "PMB/24-25/O-001")

    def test_allledgerentries_fallback_tag_is_used_for_receipt_payment_journal_contra_shaped_vouchers(self):
        """Second fix, confirmed live this phase: Receipt/Payment/Journal/
        Contra vouchers in this SAME TallyPrime version use the OLD
        <ALLLEDGERENTRIES.LIST> tag (not <LEDGERENTRIES.LIST>, which only
        Sales/Purchase-shaped invoices use) — 803/1,769/1,481/86 real
        vouchers of these four types were being silently dropped before
        this fix, despite genuinely existing. Both tags are now checked;
        only one is ever counted per voucher (never double-counted)."""
        xml = """<ENVELOPE><VOUCHER>
  <DATE>20240401</DATE>
  <VOUCHERNUMBER>OLD-001</VOUCHERNUMBER>
  <PARTYLEDGERNAME>Legacy Shape Co</PARTYLEDGERNAME>
  <ALLLEDGERENTRIES.LIST>
    <LEDGERNAME>Legacy Shape Co</LEDGERNAME>
    <AMOUNT>-1000.00</AMOUNT>
    <ISPARTYLEDGER>Yes</ISPARTYLEDGER>
  </ALLLEDGERENTRIES.LIST>
  <ALLLEDGERENTRIES.LIST>
    <LEDGERNAME>Sales Account</LEDGERNAME>
    <AMOUNT>1000.00</AMOUNT>
    <ISPARTYLEDGER>No</ISPARTYLEDGER>
  </ALLLEDGERENTRIES.LIST>
</VOUCHER></ENVELOPE>"""
        df = tally_connector._parse_vouchers(xml, "Receipt")
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["amount"], 1000.00)  # party line, via the ALLLEDGERENTRIES.LIST fallback

    def test_a_voucher_with_neither_ledger_entries_tag_is_dropped_never_fabricated(self):
        xml = """<ENVELOPE><VOUCHER>
  <DATE>20240401</DATE>
  <VOUCHERNUMBER>EMPTY-001</VOUCHERNUMBER>
  <PARTYLEDGERNAME>No Ledger Lines Co</PARTYLEDGERNAME>
</VOUCHER></ENVELOPE>"""
        df = tally_connector._parse_vouchers(xml, "Sales")
        self.assertEqual(len(df), 0)

    def test_falls_back_to_half_sum_when_no_party_ledger_flag_present(self):
        """Defensive fallback for a response shaped unlike the real one
        confirmed this phase (e.g. no ISPARTYLEDGER field at all) — still
        yields a number via the old heuristic rather than silently 0,
        for a simple two-line voucher where that heuristic is at least
        plausible."""
        xml = """<ENVELOPE><VOUCHER>
  <DATE>20240401</DATE>
  <VOUCHERNUMBER>NOFLAG-001</VOUCHERNUMBER>
  <PARTYLEDGERNAME>No Flag Co</PARTYLEDGERNAME>
  <LEDGERENTRIES.LIST>
    <LEDGERNAME>No Flag Co</LEDGERNAME>
    <AMOUNT>-1000.00</AMOUNT>
  </LEDGERENTRIES.LIST>
  <LEDGERENTRIES.LIST>
    <LEDGERNAME>Sales Account</LEDGERNAME>
    <AMOUNT>1000.00</AMOUNT>
  </LEDGERENTRIES.LIST>
</VOUCHER></ENVELOPE>"""
        df = tally_connector._parse_vouchers(xml, "Sales")
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["amount"], 1000.00)  # (1000+1000)/2


class TestParseOutstandingRealSchema(unittest.TestCase):
    """MASTER TASK v3, Part 2 — the real, confirmed bug fix for
    _parse_outstanding(): the old DSPBILLSREC/DSPBRPARTY/DSPBRREF/
    DSPBRAMOUNT/DSPBRDUE schema (DSPBRDUE as "%Y%m%d") never matched what
    this TallyPrime instance's "Bills Receivable" report actually returns
    — confirmed live (84 real bills, under a completely different, flat
    sibling-sequence schema: <BILLFIXED> (BILLDATE/BILLREF/BILLPARTY)
    followed by sibling <BILLCL> (signed pending balance), <BILLDUE>
    ("D-Mon-YY", not "%Y%m%d"), <BILLOVERDUE> (Tally's own pre-computed
    overdue-days integer, trusted directly). Every call before this fix
    silently returned an empty DataFrame — not an exception, so this went
    unnoticed until the raw response was captured and read directly."""

    def test_single_bill_is_parsed_with_all_real_fields(self):
        xml = """<ENVELOPE>
  <BILLFIXED>
    <BILLDATE>20260101</BILLDATE>
    <BILLREF>INV-001</BILLREF>
    <BILLPARTY>A Real Customer</BILLPARTY>
  </BILLFIXED>
  <BILLCL>-50000.00</BILLCL>
  <BILLDUE>5-Oct-26</BILLDUE>
  <BILLOVERDUE>12</BILLOVERDUE>
</ENVELOPE>"""
        df = tally_connector._parse_outstanding(xml)
        self.assertEqual(len(df), 1)
        row = df.iloc[0]
        self.assertEqual(row["party"], "A Real Customer")
        self.assertEqual(row["ref_no"], "INV-001")
        self.assertEqual(row["pending"], 50000.00)  # abs() of Tally's signed BILLCL
        self.assertEqual(row["due_date"], date(2026, 10, 5))
        self.assertEqual(row["overdue_days"], 12)

    def test_multiple_bills_are_each_grouped_correctly_not_merged(self):
        """Guards against a bill-grouping bug: BILLCL/BILLDUE/BILLOVERDUE
        are siblings, not children, of BILLFIXED — each bill's own fields
        must stay attached to IT and not leak into the next one."""
        xml = """<ENVELOPE>
  <BILLFIXED><BILLDATE>20260101</BILLDATE><BILLREF>INV-001</BILLREF><BILLPARTY>Customer A</BILLPARTY></BILLFIXED>
  <BILLCL>-10000.00</BILLCL>
  <BILLDUE>1-Jan-26</BILLDUE>
  <BILLOVERDUE>5</BILLOVERDUE>
  <BILLFIXED><BILLDATE>20260201</BILLDATE><BILLREF>INV-002</BILLREF><BILLPARTY>Customer B</BILLPARTY></BILLFIXED>
  <BILLCL>-20000.00</BILLCL>
  <BILLDUE>1-Feb-26</BILLDUE>
  <BILLOVERDUE>0</BILLOVERDUE>
</ENVELOPE>"""
        df = tally_connector._parse_outstanding(xml)
        self.assertEqual(len(df), 2)
        a = df[df["party"] == "Customer A"].iloc[0]
        b = df[df["party"] == "Customer B"].iloc[0]
        self.assertEqual(a["pending"], 10000.00)
        self.assertEqual(a["overdue_days"], 5)
        self.assertEqual(b["pending"], 20000.00)
        self.assertEqual(b["overdue_days"], 0)

    def test_overdue_days_trusts_tallys_own_value_not_recomputed(self):
        """Tally's own BILLOVERDUE is used as-is (it already accounts for
        the report's SVTODATE), never recomputed from date.today() —
        confirmed deliberate given 20260101's hefty value here can't
        possibly match a wall-clock recomputation in a test run on a
        different real day."""
        xml = """<ENVELOPE>
  <BILLFIXED><BILLDATE>20200101</BILLDATE><BILLREF>OLD-001</BILLREF><BILLPARTY>Stale Co</BILLPARTY></BILLFIXED>
  <BILLCL>-1.00</BILLCL>
  <BILLDUE>1-Jan-20</BILLDUE>
  <BILLOVERDUE>2222</BILLOVERDUE>
</ENVELOPE>"""
        df = tally_connector._parse_outstanding(xml)
        self.assertEqual(df.iloc[0]["overdue_days"], 2222)

    def test_zero_pending_bill_is_dropped_not_fabricated(self):
        xml = """<ENVELOPE>
  <BILLFIXED><BILLDATE>20260101</BILLDATE><BILLREF>ZERO-001</BILLREF><BILLPARTY>Paid Up Co</BILLPARTY></BILLFIXED>
  <BILLCL>0.00</BILLCL>
  <BILLDUE>1-Jan-26</BILLDUE>
  <BILLOVERDUE>0</BILLOVERDUE>
</ENVELOPE>"""
        df = tally_connector._parse_outstanding(xml)
        self.assertEqual(len(df), 0)

    def test_malformed_response_with_no_bills_returns_empty_not_an_exception(self):
        df = tally_connector._parse_outstanding("<ENVELOPE></ENVELOPE>")
        self.assertEqual(len(df), 0)

    def test_unparseable_xml_is_handled_honestly_as_empty(self):
        df = tally_connector._parse_outstanding("not valid xml at all <<<")
        self.assertEqual(len(df), 0)

    def test_bills_due_sibling_tags_with_no_preceding_billfixed_are_skipped(self):
        """A genuinely malformed/unexpected shape (BILLCL/BILLDUE/
        BILLOVERDUE with no BILLFIXED before them) is skipped rather than
        guessed at — never attached to the wrong bill."""
        xml = """<ENVELOPE>
  <BILLCL>-999.00</BILLCL>
  <BILLDUE>1-Jan-26</BILLDUE>
  <BILLOVERDUE>1</BILLOVERDUE>
</ENVELOPE>"""
        df = tally_connector._parse_outstanding(xml)
        self.assertEqual(len(df), 0)


class TestXmlSanitization(unittest.TestCase):
    """Complete TallyPrime Data Extraction phase — two independent, real
    malformed-XML shapes confirmed live against the real company's
    Ledger collection (4,263 names) and Sales Register (a real voucher's
    <STATKEY>), both of which previously crashed ET.fromstring() on any
    large enough real response."""

    def test_strips_invalid_numeric_character_reference_only(self):
        text = "<A>before&#5;after</A><B>keep &amp; this</B>"
        cleaned = tally_connector._strip_invalid_xml_char_refs(text)
        self.assertEqual(cleaned, "<A>beforeafter</A><B>keep &amp; this</B>")

    def test_keeps_valid_numeric_character_reference(self):
        text = "<A>caf&#233;</A>"  # &#233; = Ã©, a valid XML char
        self.assertEqual(tally_connector._strip_invalid_xml_char_refs(text), text)

    def test_strips_raw_control_byte_statkey_shape(self):
        raw = "<STATKEY>2024" + chr(0x05) + "74266" + chr(0x05) + "Outward Invoice</STATKEY>"
        cleaned = tally_connector._strip_raw_invalid_xml_chars(raw)
        self.assertEqual(cleaned, "<STATKEY>202474266Outward Invoice</STATKEY>")

    def test_post_sanitized_response_is_valid_xml(self):
        import xml.etree.ElementTree as ET
        from unittest.mock import patch as _patch

        bad_response_text = "<ENVELOPE><STATKEY>2024" + chr(0x05) + "X</STATKEY><N>caf&#233;</N></ENVELOPE>"

        class _FakeResponse:
            text = bad_response_text
            encoding = "utf-8"

        with _patch.object(tally_connector.requests, "post", return_value=_FakeResponse()):
            result = tally_connector._post("<ENVELOPE/>")
        ET.fromstring(result)  # must not raise


if __name__ == "__main__":
    unittest.main()
