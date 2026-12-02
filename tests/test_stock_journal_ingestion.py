"""Stock-vs-Tally Reconciliation phase — regression tests for the real
gap found and fixed while building the reconciliation engine: this
company genuinely uses Stock Journal (7 real vouchers, current FY) for
internal stock transfer/assembly, but it was entirely missing from
agent_core.tally_history.voucher_detail_ingestion's own detail-entity
list, AND its own inventory lines use different XML tags
(<INVENTORYENTRIESIN.LIST>/<INVENTORYENTRIESOUT.LIST>) than every other
voucher type's <ALLINVENTORYENTRIES.LIST> — utils.tally_connector's
_parse_voucher_details() silently returned inventory_entries=[] for
Stock Journal before this fix.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

_STOCK_JOURNAL_XML = """<ENVELOPE>
<VOUCHER>
  <DATE>20260504</DATE>
  <VOUCHERNUMBER>1</VOUCHERNUMBER>
  <PARTYLEDGERNAME></PARTYLEDGERNAME>
  <INVENTORYENTRIESIN.LIST>
    <STOCKITEMNAME>BALL AND CAP</STOCKITEMNAME>
    <ACTUALQTY> 1 No's</ACTUALQTY>
    <BILLEDQTY> 1 No's</BILLEDQTY>
    <RATE>1067315.00/No's</RATE>
    <AMOUNT>-1067315.00</AMOUNT>
  </INVENTORYENTRIESIN.LIST>
  <INVENTORYENTRIESOUT.LIST>
    <STOCKITEMNAME>E21FAXPZ-F11Z1149-5D1 EC</STOCKITEMNAME>
    <ACTUALQTY> 1 No's</ACTUALQTY>
    <BILLEDQTY> 1 No's</BILLEDQTY>
    <RATE>899415.00/No's</RATE>
    <AMOUNT>899415.00</AMOUNT>
  </INVENTORYENTRIESOUT.LIST>
</VOUCHER>
</ENVELOPE>"""

# A Sales-shaped voucher, to confirm the standard tag is still parsed
# unchanged (direction=None) after this extension.
_SALES_XML = """<ENVELOPE>
<VOUCHER>
  <DATE>20261125</DATE>
  <VOUCHERNUMBER>PMB/26-27/O-249</VOUCHERNUMBER>
  <PARTYLEDGERNAME>Acme</PARTYLEDGERNAME>
  <ALLINVENTORYENTRIES.LIST>
    <STOCKITEMNAME>OMEGA 65 5KG</STOCKITEMNAME>
    <ACTUALQTY> 5.00 KGS</ACTUALQTY>
    <BILLEDQTY> 5.00 KGS</BILLEDQTY>
    <RATE>5254.34/KGS</RATE>
    <AMOUNT>26271.70</AMOUNT>
  </ALLINVENTORYENTRIES.LIST>
</VOUCHER>
</ENVELOPE>"""


class TestParseVoucherDetailsStockJournal(unittest.TestCase):
    def test_inventory_entries_in_and_out_are_both_parsed_with_direction(self):
        from utils.tally_connector import _parse_voucher_details

        rows = _parse_voucher_details(_STOCK_JOURNAL_XML, vtype="Stock Journal")
        self.assertEqual(len(rows), 1)
        entries = rows[0]["inventory_entries"]
        self.assertEqual(len(entries), 2)

        in_entry = next(e for e in entries if e["direction"] == "in")
        out_entry = next(e for e in entries if e["direction"] == "out")
        self.assertEqual(in_entry["stock_item_name"], "BALL AND CAP")
        self.assertEqual(in_entry["actual_qty"], 1.0)
        self.assertEqual(out_entry["stock_item_name"], "E21FAXPZ-F11Z1149-5D1 EC")
        self.assertEqual(out_entry["actual_qty"], 1.0)

    def test_standard_voucher_types_still_parse_with_no_direction(self):
        """Regression guard: the extension must be purely additive —
        every pre-existing voucher type's own ALLINVENTORYENTRIES.LIST
        parsing is unchanged."""
        from utils.tally_connector import _parse_voucher_details

        rows = _parse_voucher_details(_SALES_XML, vtype="Sales")
        self.assertEqual(len(rows), 1)
        entries = rows[0]["inventory_entries"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["stock_item_name"], "OMEGA 65 5KG")
        self.assertEqual(entries[0]["actual_qty"], 5.0)
        self.assertIsNone(entries[0]["direction"])


class TestStockJournalWiredIntoIngestion(unittest.TestCase):
    def test_stock_journal_detail_is_a_real_detail_entity_type(self):
        from agent_core.tally_history.voucher_detail_ingestion import _DETAIL_ENTITY_TYPES

        mapping = dict(_DETAIL_ENTITY_TYPES)
        self.assertEqual(mapping.get("stock_journal_detail"), "Stock Journal")

    def test_stock_journal_detail_has_a_stable_key_definition(self):
        from agent_core.tally_history.keys import STABLE_FIELDS

        self.assertIn("stock_journal_detail", STABLE_FIELDS)


if __name__ == "__main__":
    unittest.main()
