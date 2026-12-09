"""The ~Rs 39.4 L stock gap in the 7 PM Daily Business Report.

get_stock_summary_total_value() computed abs(sum(signed_amounts)). Tally
returns each stock group's closing amount with its own sign, and on this
company seven of eight groups are negative while "Services" is POSITIVE
(Rs 39,44,564.20) -- so Services was subtracted instead of added:

    abs(sum(...)) =   84,80,342.83   reported
    sum(abs(...)) = 1,63,69,471.23   correct
    error         =   78,89,128.40   = 2 x Services

The fixture below is the REAL eight-group response measured live from
Tally on 2026-12-09, so these numbers are the production ones, not
invented. Corroboration: sum(abs(...)) equals the EXPLODED report's own
item-level total to the paisa (135 items summing exactly to their 8
group headers).

Hermetic: Tally's HTTP POST is stubbed; no network, no data store.
"""
from __future__ import annotations

import unittest
from unittest.mock import patch

import tally_mcp

# Live-measured, 2026-12-09, "Permaweld Private Limited 2026-27".
REAL_GROUPS = [
    ("Finalloy", -365600.00),
    ("MAGNA", -1928906.78),
    ("OMEGA", -6097249.75),
    ("Services", 3944564.20),   # the one positive group
    ("TLV Traps", -2985766.37),
    ("VALVES", -896856.30),
    ("VELPLEX", -59940.00),
    ("ZETA LUBE", -90587.83),
]

CORRECT_TOTAL = 16369471.23       # sum of absolute values
OLD_BUGGY_TOTAL = 8480342.83      # abs() of the signed sum
SERVICES = 3944564.20
PHYSICAL_ONLY = CORRECT_TOTAL - SERVICES   # 1,24,24,907.03


def _response(groups) -> str:
    rows = "".join(
        f"<DSPACCNAME><DSPDISPNAME>{name}</DSPDISPNAME></DSPACCNAME>"
        f"<DSPSTKINFO><DSPSTKCL><DSPCLQTY></DSPCLQTY><DSPCLRATE></DSPCLRATE>"
        f"<DSPCLAMTA>{amount}</DSPCLAMTA></DSPSTKCL></DSPSTKINFO>"
        for name, amount in groups
    )
    return f"<ENVELOPE>{rows}</ENVELOPE>"


class TestStockSummaryTotalSign(unittest.TestCase):
    def _call(self, groups=REAL_GROUPS):
        with patch.object(tally_mcp, "_post_xml", return_value=_response(groups)):
            return tally_mcp.get_stock_summary_total_value("2026-04-01", "2026-12-09")

    # ── the bug ──────────────────────────────────────────────────────

    def test_the_real_eight_group_response_totals_correctly(self):
        result = self._call()
        self.assertEqual(result["status"], "success")
        self.assertAlmostEqual(result["total_value"], CORRECT_TOTAL, places=2)

    def test_the_old_buggy_total_is_not_produced(self):
        """Guards the exact regression: 84,80,342.83 must never come back."""
        result = self._call()
        self.assertNotAlmostEqual(result["total_value"], OLD_BUGGY_TOTAL, places=2)

    def test_the_error_was_exactly_twice_the_positive_group(self):
        """Pins the arithmetic so the cause stays documented in code."""
        self.assertAlmostEqual(CORRECT_TOTAL - OLD_BUGGY_TOTAL, 2 * SERVICES, places=2)

    def test_a_single_opposite_sign_group_does_not_cancel_the_rest(self):
        groups = [("A", -100.0), ("B", 40.0)]
        with patch.object(tally_mcp, "_post_xml", return_value=_response(groups)):
            result = tally_mcp.get_stock_summary_total_value("2026-04-01", "2026-12-09")
        self.assertAlmostEqual(result["total_value"], 140.0, places=2)

    # ── by_group, so the Services question is visible to callers ─────

    def test_every_group_is_reported_with_its_own_sign(self):
        result = self._call()
        groups = result["by_group"]
        self.assertEqual(len(groups), len(REAL_GROUPS))
        self.assertAlmostEqual(groups["Services"]["raw_amount"], SERVICES, places=2)
        self.assertAlmostEqual(groups["Services"]["amount"], SERVICES, places=2)
        self.assertAlmostEqual(groups["OMEGA"]["raw_amount"], -6097249.75, places=2)
        self.assertAlmostEqual(groups["OMEGA"]["amount"], 6097249.75, places=2)

    def test_by_group_lets_a_caller_derive_physical_only_stock(self):
        """A caller wanting physical stock must exclude Services itself —
        this function must not guess, but must make it possible."""
        result = self._call()
        physical = sum(
            g["amount"] for name, g in result["by_group"].items() if name != "Services"
        )
        self.assertAlmostEqual(physical, PHYSICAL_ONLY, places=2)

    # ── unchanged behaviour ──────────────────────────────────────────

    def test_an_all_negative_response_is_unaffected_by_the_fix(self):
        """The case the original author verified still behaves the same —
        when every group shares a sign, abs(sum) and sum(abs) agree."""
        groups = [(n, a) for n, a in REAL_GROUPS if a < 0]
        expected = sum(abs(a) for _, a in groups)
        with patch.object(tally_mcp, "_post_xml", return_value=_response(groups)):
            result = tally_mcp.get_stock_summary_total_value("2026-04-01", "2026-12-09")
        self.assertAlmostEqual(result["total_value"], expected, places=2)
        self.assertAlmostEqual(abs(sum(a for _, a in groups)), expected, places=2)

    def test_an_empty_report_is_still_unavailable_not_a_fabricated_zero(self):
        with patch.object(tally_mcp, "_post_xml", return_value="<ENVELOPE></ENVELOPE>"):
            result = tally_mcp.get_stock_summary_total_value("2026-04-01", "2026-12-09")
        self.assertEqual(result["status"], "unavailable")
        self.assertNotIn("total_value", result)

    def test_a_blank_amount_row_is_skipped_not_counted_as_zero(self):
        groups_xml = _response([("A", -100.0)]).replace(
            "</ENVELOPE>",
            "<DSPACCNAME><DSPDISPNAME>Blank</DSPDISPNAME></DSPACCNAME>"
            "<DSPSTKINFO><DSPSTKCL><DSPCLAMTA></DSPCLAMTA></DSPSTKCL></DSPSTKINFO></ENVELOPE>",
        )
        with patch.object(tally_mcp, "_post_xml", return_value=groups_xml):
            result = tally_mcp.get_stock_summary_total_value("2026-04-01", "2026-12-09")
        self.assertAlmostEqual(result["total_value"], 100.0, places=2)
        self.assertNotIn("Blank", result["by_group"])


if __name__ == "__main__":
    unittest.main()
