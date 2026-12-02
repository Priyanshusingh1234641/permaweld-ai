"""MD-priority sales reconciliation pass (2026-12-02) —
agent_core/tally_history/cross_company_dedup.py. Real bug: a company-
split resync can leave the SAME real voucher/bill/ledger recorded
twice under two different company labels (confirmed live — see that
module's own docstring for the exact real examples found).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.tally_history import cross_company_dedup as dedup

MOD_COMPANIES = "utils.tally_company.get_target_companies"


def _rec(data: dict, ingested_at: str = "2026-01-01T00:00:00+00:00") -> dict:
    return {"data": data, "ingested_at": ingested_at}


class TestDedupeCrossCompanyVoucherRecords(unittest.TestCase):
    def test_single_record_group_untouched(self):
        records = [_rec({"date": "2026-05-18", "voucher_no": "V1", "vch_type": "Sales", "party": "Acme", "source_company": "New Co"})]
        with patch(MOD_COMPANIES, return_value=[{"name": "New Co"}]):
            result = dedup.dedupe_cross_company_voucher_records(records)
        self.assertEqual(result, records)

    def test_prefers_current_company_when_party_renamed_across_split(self):
        """Mirrors the exact real find: same voucher, party renamed
        ("VALV TECHNOLOGIES PRIVATE LIMITED" -> "...  Dr") across the
        split — date+voucher_no+vch_type still matches."""
        old = _rec({"date": "2026-05-18", "voucher_no": "V-003", "vch_type": "Sales", "party": "VALV TECHNOLOGIES PRIVATE LIMITED", "amount": 3478484.0, "source_company": "Permaweld Private Limited 2025-2026"})
        new = _rec({"date": "2026-05-18", "voucher_no": "V-003", "vch_type": "Sales", "party": "VALV TECHNOLOGIES PRIVATE LIMITED Dr", "amount": 3478484.0, "source_company": "Permaweld Private Limited 2026-27"})
        with patch(MOD_COMPANIES, return_value=[{"name": "Permaweld Private Limited 2025-2026"}, {"name": "Permaweld Private Limited 2026-27"}]):
            result = dedup.dedupe_cross_company_voucher_records([old, new])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["data"]["source_company"], "Permaweld Private Limited 2026-27")

    def test_falls_back_to_most_recently_ingested_when_neither_is_current(self):
        older = _rec({"date": "2026-05-18", "voucher_no": "V-003", "vch_type": "Sales", "party": "A", "source_company": "Ancient Co"}, ingested_at="2026-01-01T00:00:00+00:00")
        newer = _rec({"date": "2026-05-18", "voucher_no": "V-003", "vch_type": "Sales", "party": "B", "source_company": "Old Co"}, ingested_at="2026-06-01T00:00:00+00:00")
        with patch(MOD_COMPANIES, return_value=[{"name": "Some Other Current Co"}]):
            result = dedup.dedupe_cross_company_voucher_records([older, newer])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["data"]["source_company"], "Old Co")

    def test_distinct_vouchers_never_merged(self):
        v1 = _rec({"date": "2026-05-18", "voucher_no": "V1", "vch_type": "Sales", "party": "A", "source_company": "Co"})
        v2 = _rec({"date": "2026-05-19", "voucher_no": "V2", "vch_type": "Sales", "party": "B", "source_company": "Co"})
        with patch(MOD_COMPANIES, return_value=[{"name": "Co"}]):
            result = dedup.dedupe_cross_company_voucher_records([v1, v2])
        self.assertEqual(len(result), 2)

    def test_empty_input(self):
        with patch(MOD_COMPANIES, return_value=[]):
            self.assertEqual(dedup.dedupe_cross_company_voucher_records([]), [])


class TestDedupeCrossCompanyBillRecords(unittest.TestCase):
    def test_collapses_identical_bill_state_across_companies(self):
        old = _rec({"ref_no": "R1", "due_date": "2026-06-01", "pending": "5000.00", "party": "Acme", "source_company": "Old Co"})
        new = _rec({"ref_no": "R1", "due_date": "2026-06-01", "pending": "5000.00", "party": "Acme Ltd", "source_company": "New Co"})
        with patch(MOD_COMPANIES, return_value=[{"name": "Old Co"}, {"name": "New Co"}]):
            result = dedup.dedupe_cross_company_bill_records([old, new])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["data"]["source_company"], "New Co")

    def test_never_collapses_a_real_part_payment_under_the_same_company(self):
        """Different pending amounts for the same ref_no/due_date under
        the SAME company is real, intentional append-only history (a
        part-payment) — must stay as two separate records."""
        before_payment = _rec({"ref_no": "R1", "due_date": "2026-06-01", "pending": "5000.00", "party": "Acme", "source_company": "Co"})
        after_payment = _rec({"ref_no": "R1", "due_date": "2026-06-01", "pending": "2000.00", "party": "Acme", "source_company": "Co"})
        with patch(MOD_COMPANIES, return_value=[{"name": "Co"}]):
            result = dedup.dedupe_cross_company_bill_records([before_payment, after_payment])
        self.assertEqual(len(result), 2)


class TestDedupeCrossCompanyLedgerRecords(unittest.TestCase):
    def test_prefers_current_company_balance_over_stale_old_one(self):
        """Mirrors the exact real find: a ledger with a real nonzero
        balance under the old company (since genuinely settled) and
        0/None under the new one — summing both would resurrect a
        stale, already-paid debt."""
        old = _rec({"name": "AKZO NOBEL COATING INDIA P LTD", "closing_balance": "63,720.00", "source_company": "Old Co"})
        new = _rec({"name": "AKZO NOBEL COATING INDIA P LTD", "closing_balance": "0.00", "source_company": "New Co"})
        with patch(MOD_COMPANIES, return_value=[{"name": "Old Co"}, {"name": "New Co"}]):
            result = dedup.dedupe_cross_company_ledger_records([old, new])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["data"]["closing_balance"], "0.00")

    def test_distinct_ledger_names_never_merged(self):
        a = _rec({"name": "Vendor A", "closing_balance": "100", "source_company": "Co"})
        b = _rec({"name": "Vendor B", "closing_balance": "200", "source_company": "Co"})
        with patch(MOD_COMPANIES, return_value=[{"name": "Co"}]):
            result = dedup.dedupe_cross_company_ledger_records([a, b])
        self.assertEqual(len(result), 2)


if __name__ == "__main__":
    unittest.main()
