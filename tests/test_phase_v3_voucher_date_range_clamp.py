"""MASTER TASK v3 — date-range fix.

Real incident this fixes (confirmed live against the actual Tally
instance): TallyPrime's "Voucher Register" report does not reliably
honor SVFROMDATE/SVTODATE for every requested window. Scoping a Sales
fetch to April 2024 alone (SVFROMDATE=20240401, SVTODATE=20240430)
returned vouchers all the way through 2025-07-15 — well outside the
requested window — while most other single-month windows tested the
same way were correctly bounded. Reproduced twice, not a timing fluke.
No pattern found (not "from == books start", not response size, not
request order) — this is Tally's own report engine, not something
fixable from this side.

Since the server-side filter can silently over-return, every voucher
fetch now clamps its own already-parsed result to the exact
[from_date, to_date] window it asked for. This can only ever DROP a row
Tally incorrectly included — it cannot recover a row Tally incorrectly
omitted (a silent under-return is a different, structurally
undetectable failure this clamp does not address).

No test here makes a real network call — every test mocks
utils.tally_connector._post() with synthetic XML, matching this
module's own existing test convention (see
tests/test_phase100_tally_readonly_connection.py).
"""
from __future__ import annotations

import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from utils import tally_connector as tc


def _voucher_xml(entries: list[tuple[str, str, str, str]]) -> str:
    """entries: (date YYYYMMDD, voucher_no, party, amount) tuples. Builds
    a minimal but realistic <VOUCHER> block per entry — one
    LEDGERENTRIES.LIST with ISPARTYLEDGER=Yes, matching the real shape
    _parse_vouchers() expects."""
    vouchers = "".join(
        f"""<VOUCHER>
  <DATE>{d}</DATE>
  <VOUCHERNUMBER>{vno}</VOUCHERNUMBER>
  <PARTYLEDGERNAME>{party}</PARTYLEDGERNAME>
  <LEDGERENTRIES.LIST>
    <LEDGERNAME>{party}</LEDGERNAME>
    <AMOUNT>{amt}</AMOUNT>
    <ISPARTYLEDGER>Yes</ISPARTYLEDGER>
  </LEDGERENTRIES.LIST>
</VOUCHER>"""
        for d, vno, party, amt in entries
    )
    return f"<ENVELOPE>{vouchers}</ENVELOPE>"


class FakeResponse:
    def __init__(self, text: str):
        self.text = text
        self.encoding = "utf-8"


class TestClampVouchersToDateRange(unittest.TestCase):
    """_clamp_vouchers_to_date_range() directly, no HTTP involved."""

    def test_drops_rows_outside_the_requested_window(self):
        df = pd.DataFrame({
            "date": [datetime(2024, 5, 1), datetime(2024, 6, 15), datetime(2025, 7, 15)],
            "voucher_no": ["1", "2", "3"],
            "party": ["A", "B", "C"],
            "vch_type": ["Sales", "Sales", "Sales"],
            "amount": [100.0, 200.0, 300.0],
        })
        clamped = tc._clamp_vouchers_to_date_range(df, "20240601", "20240630")
        self.assertEqual(list(clamped["voucher_no"]), ["2"])

    def test_keeps_rows_on_the_exact_boundary_dates(self):
        df = pd.DataFrame({
            "date": [datetime(2024, 6, 1), datetime(2024, 6, 30)],
            "voucher_no": ["1", "2"],
            "party": ["A", "B"],
            "vch_type": ["Sales", "Sales"],
            "amount": [100.0, 200.0],
        })
        clamped = tc._clamp_vouchers_to_date_range(df, "20240601", "20240630")
        self.assertEqual(len(clamped), 2)

    def test_empty_dataframe_passes_through_unchanged(self):
        df = pd.DataFrame()
        clamped = tc._clamp_vouchers_to_date_range(df, "20240601", "20240630")
        self.assertTrue(clamped.empty)


class TestFetchSalesLiveClampsTheOverReturnBug(unittest.TestCase):
    """fetch_sales_live() end to end (mocked HTTP) — reproduces the real
    incident: a response scoped to June 2024 alone that (as Tally
    actually did) also includes vouchers from outside that window."""

    def test_over_returned_vouchers_outside_the_window_are_dropped(self):
        xml = _voucher_xml([
            ("20240401", "SA-1", "Early Co", "1000"),  # before the window
            ("20240610", "SA-2", "June Co", "2000"),   # inside the window
            ("20250715", "SA-3", "Late Co", "3000"),   # after the window — the real bug
        ])
        with patch.object(tc, "_post", return_value=xml):
            df = tc.fetch_sales_live(from_date="20240601", to_date="20240630")

        self.assertEqual(list(df["voucher_no"]), ["SA-2"])

    def test_a_correctly_bounded_response_is_unaffected(self):
        xml = _voucher_xml([("20240715", "SA-9", "July Co", "500")])
        with patch.object(tc, "_post", return_value=xml):
            df = tc.fetch_sales_live(from_date="20240701", to_date="20240731")

        self.assertEqual(list(df["voucher_no"]), ["SA-9"])


class TestFetchPurchasesLiveClampsTheOverReturnBug(unittest.TestCase):
    def test_over_returned_vouchers_outside_the_window_are_dropped(self):
        xml = _voucher_xml([
            ("20240610", "PU-1", "In Window", "2000"),
            ("20250715", "PU-2", "Out Of Window", "3000"),
        ])
        with patch.object(tc, "_post", return_value=xml):
            df = tc.fetch_purchases_live(from_date="20240601", to_date="20240630")

        self.assertEqual(list(df["voucher_no"]), ["PU-1"])


class TestFetchVoucherTypeLiveClampsTheOverReturnBug(unittest.TestCase):
    """Covers receipts/payments/journal/contra/returns — all routed
    through the one shared _fetch_voucher_type_live()."""

    def test_over_returned_vouchers_outside_the_window_are_dropped(self):
        xml = _voucher_xml([
            ("20240610", "RC-1", "In Window", "2000"),
            ("20250715", "RC-2", "Out Of Window", "3000"),
        ])
        with patch.object(tc, "_post", return_value=xml):
            df = tc.fetch_receipts_live(from_date="20240601", to_date="20240630")

        self.assertEqual(list(df["voucher_no"]), ["RC-1"])


class TestClampDetailRowsToDateRange(unittest.TestCase):
    """_clamp_detail_rows_to_date_range() directly — the list[dict] shape
    fetch_voucher_register_detail_live() returns, date still raw
    YYYYMMDD text at this point."""

    def test_drops_rows_outside_the_requested_window(self):
        rows = [
            {"date": "20240401", "voucher_no": "1"},
            {"date": "20240615", "voucher_no": "2"},
            {"date": "20250715", "voucher_no": "3"},
        ]
        clamped = tc._clamp_detail_rows_to_date_range(rows, "20240601", "20240630")
        self.assertEqual([r["voucher_no"] for r in clamped], ["2"])

    def test_a_row_with_no_date_is_kept_not_dropped(self):
        rows = [{"date": None, "voucher_no": "1"}, {"date": "20250715", "voucher_no": "2"}]
        clamped = tc._clamp_detail_rows_to_date_range(rows, "20240601", "20240630")
        self.assertEqual([r["voucher_no"] for r in clamped], ["1"])


class TestFetchVoucherRegisterDetailLiveClampsTheOverReturnBug(unittest.TestCase):
    def test_over_returned_detail_rows_outside_the_window_are_dropped(self):
        xml = """<ENVELOPE>
  <VOUCHER>
    <DATE>20240610</DATE>
    <VOUCHERNUMBER>SA-DET-1</VOUCHERNUMBER>
    <PARTYLEDGERNAME>In Window</PARTYLEDGERNAME>
  </VOUCHER>
  <VOUCHER>
    <DATE>20250715</DATE>
    <VOUCHERNUMBER>SA-DET-2</VOUCHERNUMBER>
    <PARTYLEDGERNAME>Out Of Window</PARTYLEDGERNAME>
  </VOUCHER>
</ENVELOPE>"""
        with patch.object(tc, "_post", return_value=xml):
            rows = tc.fetch_voucher_register_detail_live("Sales", "20240601", "20240630")

        self.assertEqual([r["voucher_no"] for r in rows], ["SA-DET-1"])


if __name__ == "__main__":
    unittest.main()
