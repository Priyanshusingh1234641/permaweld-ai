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


class TestNearDateCrossCompanyDedup(unittest.TestCase):
    """Phase B, Tally Full Accuracy (2026-12-05) — real duplicates found
    live diffing Tally's own Purchase/Receipt Registers against the
    stored data for FY2026-27: same voucher_no + vch_type + amount
    recorded a few days apart in each company's own books (manual entry
    lag across the split), which the exact-date-only Tier 1 above
    cannot catch. See cross_company_dedup.py's own module docstring for
    the exact real examples these mirror."""

    def test_same_voucher_amount_within_window_is_merged(self):
        """Mirrors Receipt '261' (Toyota Kirloskar): same voucher_no,
        vch_type, amount, 1 day apart — must collapse to one record,
        preferring the current company."""
        old = _rec({"date": "2026-09-02", "voucher_no": "261", "vch_type": "Receipt", "party": "Toyota Kirloskar Motors Pvt.Ltd- Unit-2", "amount": 40120.0, "source_company": "Permaweld Private Limited 2025-2026"})
        new = _rec({"date": "2026-09-03", "voucher_no": "261", "vch_type": "Receipt", "party": "Toyota Kirloskar Motors Pvt.Ltd- Unit-2", "amount": 40120.0, "source_company": "Permaweld Private Limited 2026-27"})
        with patch(MOD_COMPANIES, return_value=[{"name": "Permaweld Private Limited 2025-2026"}, {"name": "Permaweld Private Limited 2026-27"}]):
            result = dedup.dedupe_cross_company_voucher_records([old, new])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["data"]["source_company"], "Permaweld Private Limited 2026-27")

    def test_same_voucher_amount_but_far_apart_in_time_is_NOT_merged(self):
        """Mirrors the confirmed FALSE match found live: Receipt '235'
        (Hindustan National Glass), same voucher_no/vch_type/amount but
        ~355 days apart — two real, separate transactions that simply
        share a small reused voucher number and a coincidentally equal
        amount. Must stay as two records."""
        a = _rec({"date": "2024-08-19", "voucher_no": "235", "vch_type": "Receipt", "party": "HINDUSTAN NATIONAL GLASS & INDUSTRIES", "amount": 114370.0, "source_company": "Permaweld Private Limited (from 1-Apr-24)"})
        b = _rec({"date": "2025-08-09", "voucher_no": "235", "vch_type": "Receipt", "party": "HINDUSTAN NATIONAL GLASS & INDUSTRIES", "amount": 114370.0, "source_company": "Permaweld Private Limited 2025-2026"})
        with patch(MOD_COMPANIES, return_value=[{"name": "Permaweld Private Limited (from 1-Apr-24)"}, {"name": "Permaweld Private Limited 2025-2026"}]):
            result = dedup.dedupe_cross_company_voucher_records([a, b])
        self.assertEqual(len(result), 2)

    def test_same_voucher_amount_same_company_only_is_NOT_merged(self):
        """A single company's own two records sharing voucher_no+amount
        (e.g. two genuinely different small cash receipts) must never
        be touched by the cross-company pass — only 1 distinct company
        is present in the group."""
        a = _rec({"date": "2026-01-01", "voucher_no": "9", "vch_type": "Receipt", "party": "X", "amount": 500.0, "source_company": "Co"})
        b = _rec({"date": "2026-01-10", "voucher_no": "9", "vch_type": "Receipt", "party": "Y", "amount": 500.0, "source_company": "Co"})
        with patch(MOD_COMPANIES, return_value=[{"name": "Co"}]):
            result = dedup.dedupe_cross_company_voucher_records([a, b])
        self.assertEqual(len(result), 2)

    def test_known_cross_company_duplicate_exception_list_handles_a_same_amount_far_apart_case(self):
        """Mirrors Credit Note 'PMB/26-27/CM-012' — same voucher_no AND
        amount, but 87 days apart, outside Tier 2's 60-day window."""
        known_dup = _rec({"date": "2026-05-05", "voucher_no": "PMB/26-27/CM-012", "vch_type": "Sales Return", "party": "MEDREICH  LTD.", "amount": 42480.0, "source_company": "Permaweld Private Limited 2025-2026"})
        keeper = _rec({"date": "2026-07-31", "voucher_no": "PMB/26-27/CM-012", "vch_type": "Sales Return", "party": "MEDREICH  LTD.", "amount": 42480.0, "source_company": "Permaweld Private Limited 2026-27"})
        with patch(MOD_COMPANIES, return_value=[{"name": "Permaweld Private Limited 2025-2026"}, {"name": "Permaweld Private Limited 2026-27"}]):
            result = dedup.dedupe_cross_company_voucher_records([known_dup, keeper])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["data"]["source_company"], "Permaweld Private Limited 2026-27")

    def test_known_cross_company_duplicate_exception_list_removes_exact_match(self):
        """Mirrors Purchase '172' vs 'PSI013017144' (same party/date,
        completely different voucher_no AND a small amount difference —
        neither Tier 1 nor Tier 2 can safely generalize to this), and
        Purchase '117571' (same voucher_no, different date AND amount).
        Both are individually documented, explicit exceptions."""
        known_dup = _rec({"date": "2026-06-03", "voucher_no": "172", "vch_type": "Purchase", "party": "ITW  PP AND F KOREA LTD.", "amount": 3637410.73, "source_company": "Permaweld Private Limited 2025-2026"})
        keeper = _rec({"date": "2026-06-03", "voucher_no": "PSI013017144", "vch_type": "Purchase", "party": "ITW  PP AND F KOREA LTD.", "amount": 3629273.27, "source_company": "Permaweld Private Limited 2026-27"})
        with patch(MOD_COMPANIES, return_value=[{"name": "Permaweld Private Limited 2025-2026"}, {"name": "Permaweld Private Limited 2026-27"}]):
            result = dedup.dedupe_cross_company_voucher_records([known_dup, keeper])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["data"]["voucher_no"], "PSI013017144")


class TestDedupeCrossCompanyBillRecords(unittest.TestCase):
    def test_carried_forward_bill_reconfirmed_under_new_company_resolves_to_current(self):
        """Phase B, Tally Full Accuracy (2026-12-05) — end-to-end real
        bug: a still-open bill, after keys.py's source_company fix,
        produces a SECOND record (new stable key) the first time it's
        reconfirmed live under a new current company, same party/ref_no/
        due_date/pending as the original. This dedup must still resolve
        the pair down to exactly one, preferring the new current
        company — confirmed live for 24 real bills this fixed."""
        carried = _rec({"ref_no": "PMB/26-27/O-164", "due_date": "2027-01-15", "pending": "60274.00", "party": "SENAPATHY WHITELEY PVT LTD", "source_company": "Permaweld Private Limited 2025-2026"})
        reconfirmed = _rec({"ref_no": "PMB/26-27/O-164", "due_date": "2027-01-15", "pending": "60274.00", "party": "SENAPATHY WHITELEY PVT LTD", "source_company": "Permaweld Private Limited 2026-27"})
        with patch(MOD_COMPANIES, return_value=[{"name": "Permaweld Private Limited 2025-2026"}, {"name": "Permaweld Private Limited 2026-27"}]):
            result = dedup.dedupe_cross_company_bill_records([carried, reconfirmed])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["data"]["source_company"], "Permaweld Private Limited 2026-27")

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
