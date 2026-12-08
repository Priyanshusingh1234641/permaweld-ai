"""A Tally restore renames the company in Tally's own display without
changing the books.

Confirmed live 2026-12-08: after restoring, the same company showed as
"Permaweld Private Limited 2026-27 (Schedule Backup)". Two things had to
hold for that not to corrupt the app's data:

  1. The app must still RECOGNISE it (verify_target_company must not
     refuse, which would abort every sync).
  2. It must be treated as the SAME company and the SAME financial year
     as before the restore — otherwise the vouchers already ingested
     under the old name stay counted alongside the same vouchers
     re-ingested under the new one, and one FY's history splits in two.

And one thing that must NOT happen: the canonical name must never be the
one sent to Tally. Tally only answers to its current display string, so
addressing it by the canonical name matches no company and yields the
silent zero-record sync already fixed once in a76dd30.

Hermetic: no Tally, no network, no files.
"""
from __future__ import annotations

import pytest

from utils import tally_company as tc

CANON = "Permaweld Private Limited 2026-27"
RESTORED = "Permaweld Private Limited 2026-27 (Schedule Backup)"
OLD_FY = "Permaweld Private Limited 2025-2026"
# A real configured company whose parenthetical is part of its identity.
PAREN_IS_REAL = "Permaweld Private Limited (from 1-Apr-24)"

CONFIGURED = [
    {"name": PAREN_IS_REAL, "from": "2024-04-01", "to": "2025-07-23"},
    {"name": OLD_FY, "from": "2025-04-01", "to": "2026-03-31"},
    {"name": CANON, "from": "2026-04-01", "to": None},
]


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setattr(tc, "get_target_companies", lambda: list(CONFIGURED))
    # The wire-name registry is module state; start every test clean.
    tc._raw_name_by_canonical.clear()
    yield
    tc._raw_name_by_canonical.clear()


class TestTheRestoreSuffixIsNotPartOfTheIdentity:
    def test_a_restored_name_canonicalises_to_the_original(self):
        assert tc.canonical_company_name(RESTORED) == CANON

    @pytest.mark.parametrize("suffix", [
        "(Schedule Backup)", "(Backup)", "(Restored)", "(Copy)", "(Duplicate)",
        "(schedule backup)", "(BACKUP)",
    ])
    def test_every_restore_marker_is_stripped(self, suffix):
        assert tc.canonical_company_name(f"{CANON} {suffix}") == CANON

    def test_a_meaningful_parenthetical_is_NEVER_stripped(self):
        # "(from 1-Apr-24)" is a real configured company's actual name.
        # Stripping any trailing bracket would collapse it into a
        # different company entirely.
        assert tc.canonical_company_name(PAREN_IS_REAL) == PAREN_IS_REAL

    def test_whitespace_and_case_do_not_change_identity(self):
        assert tc.canonical_company_name("  Permaweld   Private Limited 2026-27 ") == CANON

    def test_an_empty_name_is_handled(self):
        assert tc.canonical_company_name(None) == ""
        assert tc.canonical_company_name("") == ""


class TestTheRestoredCompanyIsStillAccepted:
    def test_verify_accepts_the_restored_display_name(self):
        assert tc.verify_target_company(lambda: RESTORED) == CANON

    def test_verify_still_accepts_the_plain_name(self):
        assert tc.verify_target_company(lambda: CANON) == CANON

    def test_an_unconfigured_company_is_still_refused(self):
        with pytest.raises(tc.CompanyMismatchError):
            tc.verify_target_company(lambda: "Some Other Firm Pvt Ltd")

    def test_a_restore_suffix_on_an_unconfigured_company_is_still_refused(self):
        # Canonicalising must not become a way to smuggle in a company
        # that was never configured.
        with pytest.raises(tc.CompanyMismatchError):
            tc.verify_target_company(lambda: "Some Other Firm Pvt Ltd (Schedule Backup)")


class TestOneFinancialYearKeepsOneHistory:
    def test_verify_returns_the_CONFIGURED_name_not_tallys_display_name(self):
        # This return value is recorded as `source_company` on every
        # ingested record (ingestion.py, master_sync.py,
        # voucher_detail_ingestion.py, tally_stock_reconciliation.py).
        # If it were Tally's display string, the restore would start a
        # second history for the same FY.
        assert tc.verify_target_company(lambda: RESTORED) == CANON
        assert "Schedule Backup" not in tc.verify_target_company(lambda: RESTORED)

    def test_records_from_before_and_after_a_restore_group_together(self):
        before = tc.verify_target_company(lambda: CANON)
        after = tc.verify_target_company(lambda: RESTORED)
        assert before == after, "same books must produce one source_company"
        # Which is what every per-company rollup keys on.
        assert len({before, after}) == 1

    def test_the_restored_name_does_not_match_a_DIFFERENT_financial_year(self):
        # Canonicalising must not blur 2026-27 into 2025-2026.
        assert tc.canonical_company_name(RESTORED) != tc.canonical_company_name(OLD_FY)
        assert tc.verify_target_company(lambda: RESTORED) != OLD_FY


class TestTallyIsStillAddressedByTheNameItKnows:
    def test_requests_are_stamped_with_tallys_display_name_after_a_restore(self):
        tc.verify_target_company(lambda: RESTORED)
        xml = tc.inject_current_company("<ENVELOPE><STATICVARIABLES></STATICVARIABLES></ENVELOPE>", CANON)
        # Tally only answers to its current display string.
        assert f"<SVCURRENTCOMPANY>{RESTORED}</SVCURRENTCOMPANY>" in xml
        assert f"<SVCURRENTCOMPANY>{CANON}</SVCURRENTCOMPANY>" not in xml

    def test_without_a_restore_the_wire_name_is_unchanged(self):
        tc.verify_target_company(lambda: CANON)
        xml = tc.inject_current_company("<ENVELOPE><STATICVARIABLES></STATICVARIABLES></ENVELOPE>", CANON)
        assert f"<SVCURRENTCOMPANY>{CANON}</SVCURRENTCOMPANY>" in xml

    def test_an_unknown_company_is_stamped_as_given(self):
        # No verification has happened, so there is nothing to translate;
        # behaviour must be exactly as it was before this change.
        xml = tc.inject_current_company("<ENVELOPE><STATICVARIABLES></STATICVARIABLES></ENVELOPE>", OLD_FY)
        assert f"<SVCURRENTCOMPANY>{OLD_FY}</SVCURRENTCOMPANY>" in xml

    def test_wire_name_falls_back_to_the_name_given(self):
        assert tc.wire_company_name(CANON) == CANON
        tc.remember_wire_company_name(CANON, RESTORED)
        assert tc.wire_company_name(CANON) == RESTORED


class TestTheConfiguredPeriodStillResolves:
    def test_the_restored_company_resolves_to_its_configured_FY_window(self):
        # get_company_period() keys on the same normaliser, so a restored
        # name must still find its own from/to dates — the range every
        # ingestion run fetches.
        assert tc.get_company_period(RESTORED) == ("2026-04-01", None)

    def test_the_older_company_window_is_untouched(self):
        assert tc.get_company_period(PAREN_IS_REAL) == ("2024-04-01", "2025-07-23")
