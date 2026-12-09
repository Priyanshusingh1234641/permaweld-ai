"""_parse_vouchers() silently dropped every voucher with no party.

The filter was `if not party or amount == 0: continue`. That is right for
the invoice-style types the parser was first written for (Sales/Purchase
always name a party) and was never revisited when Receipt/Payment/
Journal/Contra were routed through the same parser. A Journal is
typically ledger-to-ledger with no <PARTYLEDGERNAME> at all, so most of
them vanished.

Measured live, 2026-12-09, "Permaweld Private Limited 2026-27":

    Tally FY2026-27 Journal vouchers : 785
    present in the historical store  : 256   (-529, 67% lost)

    1-5 Dec 2026 window: Tally 7 journals, fetch_journal_live() returned
    1 -- the only one naming a party (Airtel). Both 3-Dec journals are
    party-less, which is why the store's journal max_date read
    2026-12-01 while Tally's was 2026-12-03.

Live impact on types that DO name a party is nil-to-trivial, so revenue
figures do not move materially: Purchase 34 detail rows / 34 parsed
(0 dropped), Sales 430 / 429 (1), Contra 71 / 71 (0).

Hermetic: XML fixtures only, no network.
"""
from __future__ import annotations

import unittest

import utils.tally_connector as tc


def _voucher(date, vno, lines, party=None):
    party_tag = f"<PARTYLEDGERNAME>{party}</PARTYLEDGERNAME>" if party is not None else ""
    entries = "".join(
        f"<ALLLEDGERENTRIES.LIST><LEDGERNAME>{n}</LEDGERNAME>"
        f"<AMOUNT>{a}</AMOUNT>"
        f"{'<ISPARTYLEDGER>Yes</ISPARTYLEDGER>' if is_party else ''}"
        f"</ALLLEDGERENTRIES.LIST>"
        for n, a, is_party in lines
    )
    return (
        f"<VOUCHER><DATE>{date}</DATE><VOUCHERNUMBER>{vno}</VOUCHERNUMBER>"
        f"{party_tag}{entries}</VOUCHER>"
    )


def _envelope(*vouchers):
    return "<ENVELOPE>" + "".join(vouchers) + "</ENVELOPE>"


# The real 1-5 Dec 2026 journal window: 7 vouchers, only JV/798 has a party.
REAL_DEC_JOURNALS = _envelope(
    _voucher("20261201", "2026-27/JV/736", [("Exp", -75177, False), ("Bank", 75177, False)]),
    _voucher("20261201", "2026-27/JV/798", [("Airtel", -19149, True), ("Exp", 19149, False)], party="Airtel"),
    _voucher("20261201", "2026-27/JV/775", [("Exp", -17896, False), ("Bank", 17896, False)]),
    _voucher("20261201", "2026-27/JV/797", [("Exp", -6132, False), ("Bank", 6132, False)]),
    _voucher("20261201", "2026-27/JV/804", [("Exp", -5330, False), ("Bank", 5330, False)]),
    _voucher("20261203", "2026-27/JV/796", [("Exp", -5821, False), ("Bank", 5821, False)]),
    _voucher("20261203", "2026-27/JV/803", [("Exp", -11095, False), ("Bank", 11095, False)]),
)


class TestPartyIsOptional(unittest.TestCase):
    def test_the_real_december_journal_window_keeps_all_seven(self):
        """The regression. One of these was kept before; all 7 are real."""
        df = tc._parse_vouchers(REAL_DEC_JOURNALS, vtype="Journal")
        self.assertEqual(len(df), 7, "all 7 real journals must be parsed, not just the one with a party")

    def test_the_last_journal_date_is_no_longer_truncated(self):
        """Both 3-Dec journals are party-less; dropping them moved the
        store's journal max_date back to 1-Dec."""
        df = tc._parse_vouchers(REAL_DEC_JOURNALS, vtype="Journal")
        self.assertEqual(df["date"].max().strftime("%Y%m%d"), "20261203")

    def test_a_party_less_voucher_is_recorded_with_an_empty_party(self):
        df = tc._parse_vouchers(
            _envelope(_voucher("20261203", "JV/796", [("Exp", -5821, False), ("Bank", 5821, False)])),
            vtype="Journal",
        )
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["party"], "")
        self.assertEqual(df.iloc[0]["voucher_no"], "JV/796")

    def test_a_present_but_empty_party_tag_is_also_kept(self):
        df = tc._parse_vouchers(
            _envelope(_voucher("20261203", "JV/1", [("Exp", -100, False), ("Bank", 100, False)], party="")),
            vtype="Journal",
        )
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["party"], "")

    def test_a_named_party_is_still_captured_and_still_uses_its_own_line(self):
        """The party-ledger amount rule is untouched by this change."""
        df = tc._parse_vouchers(
            _envelope(_voucher("20261201", "JV/798", [("Airtel", -19149, True), ("Exp", 19149, False)], party="Airtel")),
            vtype="Journal",
        )
        self.assertEqual(df.iloc[0]["party"], "Airtel")
        self.assertAlmostEqual(df.iloc[0]["amount"], 19149.0, places=2)

    # ── guards on what must NOT change ───────────────────────────────

    def test_a_zero_amount_voucher_is_still_skipped(self):
        """Deliberately kept: a summary row with no monetary amount
        carries nothing this shape represents, and the line-level parser
        preserves those in full."""
        df = tc._parse_vouchers(
            _envelope(_voucher("20261203", "JV/0", [("Exp", 0, False), ("Bank", 0, False)])),
            vtype="Journal",
        )
        self.assertTrue(df.empty)

    def test_sales_with_a_party_is_unaffected(self):
        df = tc._parse_vouchers(
            _envelope(_voucher("20261202", "S-1", [("Acme", -1000, True), ("Rev", 1000, False)], party="Acme")),
            vtype="Sales",
        )
        self.assertEqual(len(df), 1)
        self.assertEqual(df.iloc[0]["party"], "Acme")
        self.assertEqual(df.iloc[0]["vch_type"], "Sales")

    def test_a_voucher_with_no_ledger_lines_at_all_is_still_skipped(self):
        df = tc._parse_vouchers(
            _envelope("<VOUCHER><DATE>20261203</DATE><VOUCHERNUMBER>X</VOUCHERNUMBER></VOUCHER>"),
            vtype="Journal",
        )
        self.assertTrue(df.empty, "no lines means amount 0, which is still skipped")

    def test_the_legacy_and_modern_ledger_tags_both_still_work(self):
        modern = (
            "<VOUCHER><DATE>20261202</DATE><VOUCHERNUMBER>S-2</VOUCHERNUMBER>"
            "<LEDGERENTRIES.LIST><LEDGERNAME>Rev</LEDGERNAME><AMOUNT>-500</AMOUNT></LEDGERENTRIES.LIST>"
            "<LEDGERENTRIES.LIST><LEDGERNAME>Dr</LEDGERNAME><AMOUNT>500</AMOUNT></LEDGERENTRIES.LIST>"
            "</VOUCHER>"
        )
        df = tc._parse_vouchers(_envelope(modern), vtype="Sales")
        self.assertEqual(len(df), 1)
        self.assertAlmostEqual(df.iloc[0]["amount"], 500.0, places=2)


if __name__ == "__main__":
    unittest.main()
