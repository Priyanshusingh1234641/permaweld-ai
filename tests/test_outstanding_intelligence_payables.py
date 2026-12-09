"""MD-priority reconciliation pass (2026-12-02) —
fastapi_service/routers/outstanding_intelligence.py's /payables endpoint
(Sundry Creditors, the counterpart to /current's receivables). Same
direct-import convention test_live_sync_router.py already uses for
fastapi_service routers; mocks the real-data builders it calls.

Updated 2026-12-09. `total_payables` used to be the SUM of the
per-vendor ledger closing balances. That is precisely the approach the
owner ruled out on 2026-11-05 (recorded in tally_mcp.
get_balance_sheet_group_totals): "stop rebuilding the group total from
ledgers -- read it directly from Tally's own report instead, and use
ledger-level data only for party-wise detail, never as the total." The
endpoint's docstring claimed it mirrored "/current's own receivables
figure", and it did once -- but /current stopped being built that way on
2026-12-07, when the Balance Sheet ledger balance became the headline on
both sides (reference/OUTSTANDING_HEADLINE_SOURCE.md). This endpoint was
never brought along.

Measured live 2026-12-09: the ledger sum reported 30,92,575.53 over 40
vendors while Tally's own Sundry Creditors was 17,06,449.04 -- an 81%
overstatement, displayed to the MD as the "Total Payables" card on the
Outstanding page.

The old assertion (total_payables == the ledger sum) encoded that bug,
so it is replaced below rather than kept.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for p in (REPO_ROOT, FASTAPI_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import routers.outstanding_intelligence as oi  # noqa: E402

ROWS = [
    {"ledger_name": "Vendor A", "closing_balance": 50000.0, "gstin": None, "state": "Gujarat"},
    {"ledger_name": "Vendor B", "closing_balance": 10000.0, "gstin": "33AAACV1234Z1Z1", "state": "Tamil Nadu"},
]
LEDGER_SUM = 60000.0
HEADLINE = 45000.0   # Tally's own Sundry Creditors, deliberately != LEDGER_SUM


def _headline(amount, available=True, reason=None):
    return {
        "available": available,
        "amount": amount,
        "source": "tally_balance_sheet_ledger_balance",
        "synced_at": "2026-12-09T05:21:34+00:00",
        "reason": reason,
    }


def _call(role="md", rows=ROWS, headline=None, as_of="2026-12-09"):
    headline = headline if headline is not None else _headline(HEADLINE)
    with patch("agent_core.tally_history.outstanding_rollup.build_ledger_level_outstanding_from_store", return_value=rows), \
         patch("agent_core.tally_history.bills_current.headline_for", return_value=headline), \
         patch("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", return_value=as_of):
        return oi.payables(role)


class TestPayablesEndpoint(unittest.TestCase):
    def test_rejects_role_not_md_or_desk3(self):
        with self.assertRaises(Exception):
            oi.payables("desk1")

    # ── the bug ──────────────────────────────────────────────────────

    def test_total_is_tallys_group_total_not_the_ledger_sum(self):
        """The regression. These two deliberately differ, so a revert to
        summing ledgers fails here."""
        result = _call()
        self.assertEqual(result["total_payables"], HEADLINE)
        self.assertNotEqual(result["total_payables"], LEDGER_SUM)

    def test_the_ledger_sum_is_kept_visible_for_reconciliation(self):
        """Not discarded — the gap must stay inspectable, not vanish."""
        result = _call()
        self.assertEqual(result["ledger_level_sum"], LEDGER_SUM)
        self.assertEqual(result["ledger_level_difference"], LEDGER_SUM - HEADLINE)

    def test_the_headline_source_and_sync_time_are_reported(self):
        result = _call()
        self.assertEqual(result["total_payables_source"], "tally_balance_sheet_ledger_balance")
        self.assertEqual(result["total_payables_synced_at"], "2026-12-09T05:21:34+00:00")
        self.assertIsNone(result["total_payables_unavailable_reason"])

    def test_an_unavailable_headline_is_never_replaced_by_the_ledger_sum(self):
        """On payables that substitution was an 81% error today, and the
        headline-source doc records a 402% case — so it must read as
        unavailable with a reason instead."""
        result = _call(headline=_headline(None, available=False, reason="never synced for this company"))
        self.assertIsNone(result["total_payables"])
        self.assertEqual(result["total_payables_unavailable_reason"], "never synced for this company")
        self.assertEqual(result["ledger_level_sum"], LEDGER_SUM, "the detail is still reported")
        self.assertIsNone(result["ledger_level_difference"], "no difference without a headline")

    # ── unchanged behaviour ──────────────────────────────────────────

    def test_per_vendor_detail_is_unchanged(self):
        result = _call()
        self.assertEqual(result["total_vendors"], 2)
        self.assertEqual(result["top_payables"][0]["vendor"], "Vendor A")
        self.assertEqual(result["top_payables"][0]["amount"], 50000.0)
        self.assertEqual(len(result["rows"]), 2)
        self.assertFalse(result["ageing_available"])
        self.assertEqual(result["as_of"], "2026-12-09")

    def test_rows_are_sorted_largest_first(self):
        result = _call(rows=list(reversed(ROWS)))
        self.assertEqual([r["ledger_name"] for r in result["rows"]], ["Vendor A", "Vendor B"])

    def test_empty_rows_never_fabricate_a_zero_total(self):
        result = _call(role="desk3", rows=[], as_of=None)
        self.assertIsNone(result["total_vendors"])
        self.assertEqual(result["top_payables"], [])
        self.assertIsNone(result["ledger_level_sum"])

    def test_empty_rows_still_report_tallys_own_headline(self):
        """No vendor rows in the store does not mean Tally has no
        creditors — the group total is a separate, real figure."""
        result = _call(rows=[])
        self.assertEqual(result["total_payables"], HEADLINE)


if __name__ == "__main__":
    unittest.main()
