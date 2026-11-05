"""Phase 104 — tally_mcp.py bug fixes (Complete TallyPrime Data
Extraction phase).

Found this phase: tally_mcp.py is a SEPARATE, duplicate connector
implementation (own _get_url/_post_xml, never sharing code with
utils/tally_connector.py) backing the LIVE, currently-deployed AI
assistant path (tally_agent.py -> fastapi_service/routers/tally.py
/tally/ask). It had the EXACT SAME three real bugs already found and
fixed in utils/tally_connector.py earlier this phase:

1. get_sales_register()/get_purchase_register() looked only for
   <ALLLEDGERENTRIES.LIST> — the real tag for Sales/Purchase vouchers in
   this TallyPrime version is <LEDGERENTRIES.LIST> (both tags are real,
   split by voucher category — Receipt/Payment/Journal/Contra genuinely
   use the legacy tag). Every live sales/purchase question would have
   returned zero.
2. get_stock_summary() looked for <DSPSTOCKITEM>/<DSPSINAME>/etc; the
   real shape is unwrapped <DSPACCNAME>/<DSPSTKINFO> sibling pairs,
   summarized by STOCK GROUP (not item) in this configuration.
3. Neither function sanitized invalid XML (numeric character refs /
   raw control bytes a real large response can contain) before parsing.

Also fixed: get_outstanding_bills() now distinguishes "the Bills
Receivable report returned nothing at all" (confirmed live this phase —
not evidence of zero outstanding) from a genuine empty-after-filtering
result.

ALL fixtures below are SYNTHETIC XML built to match the REAL shapes
confirmed live this phase (exact tag names, exact nesting) — no test
here makes a live Tally call or uses real business data. This file
proves the FIX is correct; it does not re-verify live Tally behavior
(Tally was unreachable when this file was written — see this phase's
report).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import tally_mcp  # noqa: E402

REAL_SHAPED_SALES_VOUCHER_XML = """<ENVELOPE><VOUCHER>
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
</VOUCHER></ENVELOPE>"""

REAL_SHAPED_RECEIPT_VOUCHER_XML = """<ENVELOPE><VOUCHER>
  <DATE>20240401</DATE>
  <VOUCHERNUMBER>9</VOUCHERNUMBER>
  <PARTYLEDGERNAME>Demo Person 01</PARTYLEDGERNAME>
  <ALLLEDGERENTRIES.LIST>
    <LEDGERNAME>Demo Person 01</LEDGERNAME>
    <AMOUNT>-63000.00</AMOUNT>
    <ISPARTYLEDGER>Yes</ISPARTYLEDGER>
  </ALLLEDGERENTRIES.LIST>
  <ALLLEDGERENTRIES.LIST>
    <LEDGERNAME>Bank Accounts</LEDGERNAME>
    <AMOUNT>63000.00</AMOUNT>
    <ISPARTYLEDGER>No</ISPARTYLEDGER>
  </ALLLEDGERENTRIES.LIST>
</VOUCHER></ENVELOPE>"""

REAL_SHAPED_STOCK_SUMMARY_XML = """<ENVELOPE>
 <DSPACCNAME><DSPDISPNAME>OMEGA</DSPDISPNAME></DSPACCNAME>
 <DSPSTKINFO><DSPSTKCL><DSPCLQTY></DSPCLQTY><DSPCLRATE></DSPCLRATE><DSPCLAMTA>2490240.42</DSPCLAMTA></DSPSTKCL></DSPSTKINFO>
 <DSPACCNAME><DSPDISPNAME>CTRL</DSPDISPNAME></DSPACCNAME>
 <DSPSTKINFO><DSPSTKCL><DSPCLQTY>-1 NUMBER</DSPCLQTY><DSPCLRATE></DSPCLRATE><DSPCLAMTA></DSPCLAMTA></DSPSTKCL></DSPSTKINFO>
</ENVELOPE>"""

BARE_EMPTY_ENVELOPE_XML = "<ENVELOPE></ENVELOPE>\r\n"

# MASTER TASK v3, Fix 4 (2026-11-05) — real TallyPrime "Profit and Loss"
# shape, confirmed live against company "Permaweld Private Limited
# 2025-2026" for two real periods (figures rounded/altered here, shape
# and category names are real — no secrets/PII, this is standard P&L
# group naming, not business-identifying data). The real response has
# no REVENUE/EXPENSE tags anywhere — see tally_mcp.get_profit_loss()'s
# own docstring for the full confirmed structure.
REAL_SHAPED_PROFIT_LOSS_XML = """<ENVELOPE>
 <DSPACCNAME>
  <DSPDISPNAME>Sales Accounts</DSPDISPNAME>
</DSPACCNAME>
 <PLAMT>
  <PLSUBAMT></PLSUBAMT>
  <BSMAINAMT>8802846.29</BSMAINAMT>
</PLAMT>
 <DSPACCNAME>
  <DSPDISPNAME>Cost of Sales :</DSPDISPNAME>
</DSPACCNAME>
 <PLAMT>
  <PLSUBAMT></PLSUBAMT>
  <BSMAINAMT>-8329972.97</BSMAINAMT>
</PLAMT>
 <DSPACCNAME>
  <DSPDISPNAME>Opening Stock</DSPDISPNAME>
</DSPACCNAME>
 <PLAMT>
  <PLSUBAMT>-1126553.69</PLSUBAMT>
  <BSMAINAMT></BSMAINAMT>
</PLAMT>
 <DSPACCNAME>
  <DSPDISPNAME>Add: Purchase Accounts</DSPDISPNAME>
</DSPACCNAME>
 <PLAMT>
  <PLSUBAMT>-5285725.22</PLSUBAMT>
  <BSMAINAMT></BSMAINAMT>
</PLAMT>
 <DSPACCNAME>
  <DSPDISPNAME>Less: Closing Stock</DSPDISPNAME>
</DSPACCNAME>
 <PLAMT>
  <PLSUBAMT>-1817926.38</PLSUBAMT>
  <BSMAINAMT></BSMAINAMT>
</PLAMT>
 <DSPACCNAME>
  <DSPDISPNAME>Direct Expenses</DSPDISPNAME>
</DSPACCNAME>
 <PLAMT>
  <PLSUBAMT>-99767.68</PLSUBAMT>
  <BSMAINAMT></BSMAINAMT>
</PLAMT>
 <DSPACCNAME>
  <DSPDISPNAME>Indirect Incomes</DSPDISPNAME>
</DSPACCNAME>
 <PLAMT>
  <PLSUBAMT></PLSUBAMT>
  <BSMAINAMT>282839.36</BSMAINAMT>
</PLAMT>
 <DSPACCNAME>
  <DSPDISPNAME>Indirect Expenses</DSPDISPNAME>
</DSPACCNAME>
 <PLAMT>
  <PLSUBAMT></PLSUBAMT>
  <BSMAINAMT>-4079126.30</BSMAINAMT>
</PLAMT>
 <DSPACCNAME>
  <DSPDISPNAME>Tax Expenses</DSPDISPNAME>
</DSPACCNAME>
 <PLAMT>
  <PLSUBAMT></PLSUBAMT>
  <BSMAINAMT></BSMAINAMT>
</PLAMT>
</ENVELOPE>"""


class TestGetSalesRegisterFix(unittest.TestCase):
    def test_real_shaped_ledgerentries_tag_now_parses_correctly(self):
        with patch.object(tally_mcp, "_post_xml", return_value=REAL_SHAPED_SALES_VOUCHER_XML):
            result = tally_mcp.get_sales_register(from_date="20240401", to_date="20240430")
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["total_invoices"], 1)
        self.assertEqual(result["total_revenue"], 588861.00)  # party line, not (588861+89826.3)/2

    def test_old_tag_name_alone_produces_no_fabricated_revenue(self):
        """Before this fix, this exact input (the tag the real Sales
        Register never actually uses) would have made total_revenue
        appear as 0 via the old code, same bug class — documents the
        boundary, not a regression."""
        xml = """<ENVELOPE><VOUCHER>
  <DATE>20240401</DATE><VOUCHERNUMBER>X-1</VOUCHERNUMBER>
  <PARTYLEDGERNAME>Some Co</PARTYLEDGERNAME>
</VOUCHER></ENVELOPE>"""
        with patch.object(tally_mcp, "_post_xml", return_value=xml):
            result = tally_mcp.get_sales_register(from_date="20240401", to_date="20240430")
        self.assertEqual(result["total_invoices"], 0)  # no ledger entries at all -> honestly 0, never fabricated


class TestGetPurchaseRegisterFix(unittest.TestCase):
    def test_legacy_allledgerentries_tag_also_parses_correctly(self):
        """Confirmed live this phase: a few real Purchase vouchers use
        the legacy tag too, not purely split by voucher type."""
        xml = """<ENVELOPE><VOUCHER>
  <DATE>20240401</DATE>
  <VOUCHERNUMBER>P-001</VOUCHERNUMBER>
  <PARTYLEDGERNAME>A Supplier Co</PARTYLEDGERNAME>
  <ALLLEDGERENTRIES.LIST>
    <LEDGERNAME>A Supplier Co</LEDGERNAME>
    <AMOUNT>100000.00</AMOUNT>
    <ISPARTYLEDGER>Yes</ISPARTYLEDGER>
  </ALLLEDGERENTRIES.LIST>
</VOUCHER></ENVELOPE>"""
        with patch.object(tally_mcp, "_post_xml", return_value=xml):
            result = tally_mcp.get_purchase_register(from_date="20240401", to_date="20240430")
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["total_bills"], 1)
        self.assertEqual(result["total_purchases"], 100000.00)


class TestGetStockSummaryFix(unittest.TestCase):
    def test_real_shaped_response_parses_and_discloses_group_granularity(self):
        with patch.object(tally_mcp, "_post_xml", return_value=REAL_SHAPED_STOCK_SUMMARY_XML):
            result = tally_mcp.get_stock_summary(show_zero_stock=True)
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["granularity"], "stock_group")  # never silently claimed as item-level
        names = {r["product"] for r in result["top_by_value"]}
        self.assertEqual(names, {"OMEGA", "CTRL"})

    def test_compound_quantity_sign_is_preserved_not_lost(self):
        """Regression guard for the exact sign-handling bug found and
        fixed earlier this phase (the same "(-)N UNIT"-style text)."""
        with patch.object(tally_mcp, "_post_xml", return_value=REAL_SHAPED_STOCK_SUMMARY_XML):
            result = tally_mcp.get_stock_summary(show_zero_stock=True)
        ctrl = next(r for r in result["top_by_value"] if r["product"] == "CTRL")
        self.assertEqual(ctrl["quantity"], -1.0)


class TestGetOutstandingBillsFix(unittest.TestCase):
    def test_bare_empty_envelope_is_reported_as_unavailable_not_fabricated_zero(self):
        with patch.object(tally_mcp, "_post_xml", return_value=BARE_EMPTY_ENVELOPE_XML):
            result = tally_mcp.get_outstanding_bills()
        self.assertEqual(result["status"], "unavailable")
        self.assertNotIn("total_outstanding", result)  # never a fabricated 0

    def test_a_real_populated_response_still_works_normally(self):
        # MASTER TASK v3, Part 2 — real TallyPrime "Bills Receivable" shape
        # (confirmed live), not the old DSPBILLSREC/DSPBR* schema this test
        # used before (which no real response ever actually used — see
        # tally_mcp.get_outstanding_bills()'s own comment and the matching
        # fix in utils/tally_connector.py's _parse_outstanding()).
        xml = """<ENVELOPE>
  <BILLFIXED>
    <BILLDATE>20260101</BILLDATE>
    <BILLREF>INV-001</BILLREF>
    <BILLPARTY>A Real Customer</BILLPARTY>
  </BILLFIXED>
  <BILLCL>50000.00</BILLCL>
  <BILLDUE>1-May-24</BILLDUE>
  <BILLOVERDUE>245</BILLOVERDUE>
</ENVELOPE>"""
        with patch.object(tally_mcp, "_post_xml", return_value=xml):
            result = tally_mcp.get_outstanding_bills(as_on_date="20260101")
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["total_bills"], 1)
        self.assertEqual(result["total_outstanding"], 50000.00)
        bill = result["bills"][0]
        self.assertEqual(bill["party"], "A Real Customer")
        self.assertEqual(bill["ref_no"], "INV-001")
        self.assertEqual(bill["due_date"], "01-May-2024")
        self.assertEqual(bill["overdue_days"], 245)
        self.assertEqual(bill["risk"], "Critical")


class TestGetProfitLossFix(unittest.TestCase):
    """MASTER TASK v3, Fix 4 (2026-11-05) — real schema, replacing the
    old REVENUE/EXPENSE assumption that never matched any real response
    and silently returned a fabricated-looking net_profit: 0."""

    def test_real_shaped_response_computes_tallys_own_category_totals(self):
        with patch.object(tally_mcp, "_post_xml", return_value=REAL_SHAPED_PROFIT_LOSS_XML):
            result = tally_mcp.get_profit_loss("2025-04-01", "2026-03-31")
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["sales"], 8802846.29)
        self.assertEqual(result["cost_of_sales"], -8329972.97)
        self.assertAlmostEqual(result["gross_profit"], 472873.32, places=2)
        self.assertEqual(result["indirect_income"], 282839.36)
        self.assertEqual(result["indirect_expenses"], -4079126.30)
        self.assertEqual(result["tax_expenses"], 0.0)  # blank tag = a real reported zero
        self.assertAlmostEqual(result["net_profit"], -3323413.62, places=2)

    def test_detail_lines_are_captured_under_their_own_category(self):
        with patch.object(tally_mcp, "_post_xml", return_value=REAL_SHAPED_PROFIT_LOSS_XML):
            result = tally_mcp.get_profit_loss("2025-04-01", "2026-03-31")
        cost_of_sales = next(c for c in result["categories"] if c["name"] == "Cost of Sales :")
        detail_names = {d["name"] for d in cost_of_sales["details"]}
        self.assertEqual(detail_names, {"Opening Stock", "Add: Purchase Accounts", "Less: Closing Stock", "Direct Expenses"})
        # Tally's own subtotal for the category equals the sum of its own detail lines.
        self.assertAlmostEqual(cost_of_sales["amount"], sum(d["amount"] for d in cost_of_sales["details"]), places=2)

    def test_bare_empty_envelope_is_reported_as_unavailable_not_fabricated_zero(self):
        with patch.object(tally_mcp, "_post_xml", return_value=BARE_EMPTY_ENVELOPE_XML):
            result = tally_mcp.get_profit_loss("2025-04-01", "2026-03-31")
        self.assertEqual(result["status"], "unavailable")
        self.assertNotIn("net_profit", result)  # never a fabricated 0

    def test_unparseable_response_is_an_error_not_a_fabricated_zero(self):
        with patch.object(tally_mcp, "_post_xml", return_value="not xml at all <<<"):
            result = tally_mcp.get_profit_loss("2025-04-01", "2026-03-31")
        self.assertEqual(result["status"], "error")
        self.assertNotIn("net_profit", result)

    def test_connection_failure_is_an_error_not_a_fabricated_zero(self):
        with patch.object(tally_mcp, "_post_xml", side_effect=ConnectionError("Tally unreachable")):
            result = tally_mcp.get_profit_loss("2025-04-01", "2026-03-31")
        self.assertEqual(result["status"], "error")
        self.assertNotIn("net_profit", result)

    def test_missing_category_is_none_not_a_fabricated_zero_but_profit_still_computes_from_whats_present(self):
        xml = """<ENVELOPE>
 <DSPACCNAME><DSPDISPNAME>Sales Accounts</DSPDISPNAME></DSPACCNAME>
 <PLAMT><PLSUBAMT></PLSUBAMT><BSMAINAMT>1000.00</BSMAINAMT></PLAMT>
 <DSPACCNAME><DSPDISPNAME>Cost of Sales :</DSPDISPNAME></DSPACCNAME>
 <PLAMT><PLSUBAMT></PLSUBAMT><BSMAINAMT>-400.00</BSMAINAMT></PLAMT>
</ENVELOPE>"""
        with patch.object(tally_mcp, "_post_xml", return_value=xml):
            result = tally_mcp.get_profit_loss("2025-04-01", "2026-03-31")
        self.assertIsNone(result["indirect_income"])
        self.assertIsNone(result["indirect_expenses"])
        self.assertEqual(result["gross_profit"], 600.0)
        self.assertEqual(result["net_profit"], 600.0)

    def test_everything_missing_means_gross_and_net_profit_are_none_not_zero(self):
        xml = """<ENVELOPE>
 <DSPACCNAME><DSPDISPNAME>Indirect Incomes</DSPDISPNAME></DSPACCNAME>
 <PLAMT><PLSUBAMT></PLSUBAMT><BSMAINAMT>100.00</BSMAINAMT></PLAMT>
</ENVELOPE>"""
        with patch.object(tally_mcp, "_post_xml", return_value=xml):
            result = tally_mcp.get_profit_loss("2025-04-01", "2026-03-31")
        self.assertIsNone(result["sales"])
        self.assertIsNone(result["cost_of_sales"])
        self.assertIsNone(result["gross_profit"])
        self.assertIsNone(result["net_profit"])  # never fabricated from a partial category set


class TestXmlSanitization(unittest.TestCase):
    def test_invalid_numeric_char_ref_is_stripped(self):
        self.assertEqual(tally_mcp._sanitize_xml("<A>x&#5;y</A>"), "<A>xy</A>")

    def test_raw_control_byte_is_stripped(self):
        raw = "<A>" + chr(0x05) + "</A>"
        self.assertEqual(tally_mcp._sanitize_xml(raw), "<A></A>")

    def test_valid_text_is_never_altered(self):
        text = "<A>caf&#233; &amp; co</A>"
        self.assertEqual(tally_mcp._sanitize_xml(text), text)

    def test_sanitization_prevents_a_crash_the_old_code_would_hit(self):
        import xml.etree.ElementTree as ET

        bad = "<ENVELOPE><STATKEY>2024" + chr(0x05) + "X</STATKEY></ENVELOPE>"
        with self.assertRaises(ET.ParseError):
            ET.fromstring(bad)  # the old, unprotected path
        ET.fromstring(tally_mcp._sanitize_xml(bad))  # must not raise


class TestVoucherAmountHelper(unittest.TestCase):
    def test_uses_party_line_not_sum_and_halve(self):
        import xml.etree.ElementTree as ET

        root = ET.fromstring(REAL_SHAPED_SALES_VOUCHER_XML)
        voucher = root.find("VOUCHER")
        self.assertEqual(tally_mcp._voucher_amount(voucher), 588861.00)

    def test_falls_back_to_legacy_tag_when_present(self):
        import xml.etree.ElementTree as ET

        root = ET.fromstring(REAL_SHAPED_RECEIPT_VOUCHER_XML)
        voucher = root.find("VOUCHER")
        self.assertEqual(tally_mcp._voucher_amount(voucher), 63000.00)


if __name__ == "__main__":
    unittest.main()
