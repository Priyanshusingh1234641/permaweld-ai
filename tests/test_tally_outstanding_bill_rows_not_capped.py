"""get_outstanding_bills() capped its returned bill ROWS at 30.

Found 2026-12-08 during a per-customer Outstanding reconciliation. The
cap is display-only — `total_outstanding` and `total_bills` were always
the full figures — but comparing the app's 51-party snapshot against the
30 rows this returned produced 39 phantom "mismatches" worth an apparent
Rs 86.8 lakh, every one of which was simply a row the cap withheld.

With `limit=None` the same comparison comes out at 51 of 51 parties
matching and a difference of Rs 0.00.

Hermetic: the Tally HTTP call is stubbed, nothing leaves the machine.
"""
from __future__ import annotations

import pytest

import tally_mcp


def _fake_bills(n: int) -> str:
    """A Bills Receivable payload in the shape this environment's live
    TallyPrime actually returns: a flat, repeating sibling sequence
    directly under <ENVELOPE> — <BILLFIXED> (holding BILLDATE/BILLREF/
    BILLPARTY) followed by sibling <BILLCL>, <BILLDUE>, <BILLOVERDUE>.
    A row is emitted when BILLOVERDUE is reached. See the parser's own
    note in tally_mcp.py for why the older DSPBR* schema is wrong."""
    rows = "".join(
        f"""<BILLFIXED>
            <BILLDATE>20260401</BILLDATE>
            <BILLREF>REF-{i:03d}</BILLREF>
            <BILLPARTY>PARTY {i:03d}</BILLPARTY>
        </BILLFIXED>
        <BILLCL>{(i + 1) * 1000}.00</BILLCL>
        <BILLDUE>1-May-26</BILLDUE>
        <BILLOVERDUE>{i}</BILLOVERDUE>"""
        for i in range(n)
    )
    return f"<ENVELOPE>{rows}</ENVELOPE>"


@pytest.fixture
def stub_tally(monkeypatch):
    """Stubs the single HTTP chokepoint every reader in this module uses."""

    def _install(n: int):
        monkeypatch.setattr(tally_mcp, "_post_xml", lambda _xml: _fake_bills(n))

    return _install


class TestTheRowCapIsDisplayOnly:
    def test_the_totals_cover_every_bill_even_when_rows_are_capped(self, stub_tally):
        stub_tally(84)
        out = tally_mcp.get_outstanding_bills(as_on_date="2026-12-08")
        # The figures that matter were never truncated...
        assert out["total_bills"] == 84
        # ...but only 30 rows came back, which is what made a
        # per-customer reconciliation impossible.
        assert len(out["bills"]) == 30
        assert out["bills_truncated"] is True

    def test_limit_none_returns_every_row(self, stub_tally):
        stub_tally(84)
        out = tally_mcp.get_outstanding_bills(as_on_date="2026-12-08", limit=None)
        assert len(out["bills"]) == 84
        assert out["bills_truncated"] is False

    def test_the_row_total_then_equals_the_reported_total(self, stub_tally):
        # The property the reconciliation actually relies on: with every
        # row present, summing them reproduces total_outstanding exactly.
        stub_tally(84)
        out = tally_mcp.get_outstanding_bills(as_on_date="2026-12-08", limit=None)
        assert round(sum(b["amount"] for b in out["bills"]), 2) == round(out["total_outstanding"], 2)

    def test_summing_capped_rows_does_NOT_equal_the_total(self, stub_tally):
        # The trap this test exists to document: the default response
        # invites a comparison that is guaranteed to look wrong.
        stub_tally(84)
        out = tally_mcp.get_outstanding_bills(as_on_date="2026-12-08")
        assert round(sum(b["amount"] for b in out["bills"]), 2) != round(out["total_outstanding"], 2)

    def test_the_default_is_unchanged_for_every_existing_caller(self, stub_tally):
        import inspect

        assert inspect.signature(tally_mcp.get_outstanding_bills).parameters["limit"].default == 30

    def test_a_custom_limit_is_honoured(self, stub_tally):
        stub_tally(84)
        out = tally_mcp.get_outstanding_bills(as_on_date="2026-12-08", limit=5)
        assert len(out["bills"]) == 5
        assert out["bills_truncated"] is True

    def test_nothing_is_truncated_when_there_are_fewer_bills_than_the_cap(self, stub_tally):
        stub_tally(7)
        out = tally_mcp.get_outstanding_bills(as_on_date="2026-12-08")
        assert len(out["bills"]) == 7
        assert out["bills_truncated"] is False
