"""Shared rules for the Portal Upgradation modules (Mani's 21 May 2026).

Fully hermetic by construction — `agent_core.portal` is pure logic and
touches no file at all, so nothing here can repeat the incident where a
test burned eight real quotation numbers out of `data/quote_counter.json`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.portal import (  # noqa: E402
    GST_RATES,
    GST_STATE_CODES,
    INDIAN_STATES,
    InvalidGstinError,
    InvalidGstRateError,
    amount_in_words,
    canonical_state,
    compute_totals,
    is_home_state,
    money2,
    state_code_for,
    validate_gstin,
)


class TestStatesAndCodes(unittest.TestCase):
    def test_every_state_and_ut_is_present(self):
        # 28 states + 8 UTs, plus "Other Territory" (code 97) which real
        # GSTINs do use.
        self.assertEqual(len(INDIAN_STATES), 37)
        for expected in ("Karnataka", "Maharashtra", "Tamil Nadu", "Delhi", "Ladakh", "Lakshadweep", "Puducherry"):
            self.assertIn(expected, INDIAN_STATES, expected)

    def test_the_dropdown_list_is_alphabetical(self):
        self.assertEqual(INDIAN_STATES, sorted(INDIAN_STATES))

    def test_state_codes_are_the_real_gst_codes(self):
        for state, code in [("Karnataka", "29"), ("Maharashtra", "27"), ("Tamil Nadu", "33"),
                            ("Delhi", "07"), ("Gujarat", "24"), ("Uttar Pradesh", "09")]:
            self.assertEqual(state_code_for(state), code, state)

    def test_codes_are_unique(self):
        self.assertEqual(len(set(GST_STATE_CODES)), len(GST_STATE_CODES))

    def test_messy_user_input_still_resolves(self):
        for raw in ("karnataka", "  KARNATAKA  ", "Karnataka"):
            self.assertEqual(state_code_for(raw), "29", raw)

    def test_old_stored_names_still_resolve(self):
        """tenders.json was entered against the pre-2020 UT list."""
        self.assertEqual(canonical_state("Daman and Diu"), "Dadra and Nagar Haveli and Daman and Diu")
        self.assertEqual(state_code_for("Dadra and Nagar Haveli"), "26")
        self.assertEqual(canonical_state("Pondicherry"), "Puducherry")
        self.assertEqual(canonical_state("Orissa"), "Odisha")

    def test_an_unknown_state_gets_no_invented_code(self):
        for raw in ("", "   ", "Atlantis", "Bangalore"):
            self.assertEqual(state_code_for(raw), "", raw)
            self.assertIsNone(canonical_state(raw), raw)

    def test_home_state_detection_drives_the_gst_split(self):
        self.assertTrue(is_home_state("Karnataka"))
        self.assertTrue(is_home_state("  karnataka "))
        self.assertFalse(is_home_state("Maharashtra"))

    def test_an_unknown_state_is_never_treated_as_home(self):
        """Defaulting an unrecognised state to Karnataka would silently
        charge CGST+SGST on an inter-state sale and under-collect tax."""
        for raw in ("", "Atlantis", "karnatka"):
            self.assertFalse(is_home_state(raw), raw)


class TestMoneyRounding(unittest.TestCase):
    def test_rounds_half_up_not_bankers(self):
        """round(2.675, 2) is 2.67 in binary float; an invoice shows 2.68."""
        self.assertEqual(money2(2.675), 2.68)
        self.assertEqual(money2(0.125), 0.13)
        self.assertEqual(money2(1.005), 1.01)

    def test_ordinary_values_and_blanks(self):
        self.assertEqual(money2(1500), 1500.0)
        self.assertEqual(money2("2500.456"), 2500.46)
        self.assertEqual(money2(None), 0.0)
        self.assertEqual(money2(0), 0.0)


class TestAmountInWords(unittest.TestCase):
    def test_the_example_from_manis_email(self):
        self.assertEqual(amount_in_words(100000), "Rupees One Lakh Only")

    def test_indian_grouping_not_millions(self):
        cases = {
            0: "Rupees Zero Only",
            1: "Rupees One Only",
            19: "Rupees Nineteen Only",
            20: "Rupees Twenty Only",
            99: "Rupees Ninety Nine Only",
            100: "Rupees One Hundred Only",
            101: "Rupees One Hundred One Only",
            1000: "Rupees One Thousand Only",
            123456: "Rupees One Lakh Twenty Three Thousand Four Hundred Fifty Six Only",
            10000000: "Rupees One Crore Only",
            123456789: "Rupees Twelve Crore Thirty Four Lakh Fifty Six Thousand Seven Hundred Eighty Nine Only",
        }
        for amount, expected in cases.items():
            self.assertEqual(amount_in_words(amount), expected, amount)

    def test_paise_only_appear_when_there_are_any(self):
        self.assertEqual(amount_in_words(100), "Rupees One Hundred Only")
        self.assertEqual(amount_in_words(100.50), "Rupees One Hundred and Fifty Paise Only")
        self.assertEqual(amount_in_words(1180.05), "Rupees One Thousand One Hundred Eighty and Five Paise Only")

    def test_it_matches_the_rounded_total_it_is_printed_next_to(self):
        """The words must never disagree with the figure above them."""
        for raw in (2.675, 1234.567, 99999.994, 0.005):
            self.assertEqual(amount_in_words(raw), amount_in_words(money2(raw)), raw)

    def test_a_negative_amount_is_labelled_not_silently_dropped(self):
        self.assertTrue(amount_in_words(-500).startswith("Minus Rupees Five Hundred"))


class TestGstSplit(unittest.TestCase):
    ITEMS = [{"qty": 2, "rate": 1000}, {"qty": 1, "rate": 500}]  # subtotal 2500

    def test_karnataka_billing_is_cgst_plus_sgst(self):
        t = compute_totals(self.ITEMS, state="Karnataka", gst_rate=18)
        self.assertEqual(t["gst_type"], "CGST+SGST")
        self.assertEqual((t["cgst_rate"], t["sgst_rate"]), (9.0, 9.0))
        self.assertEqual((t["cgst_amount"], t["sgst_amount"]), (225.0, 225.0))
        self.assertEqual(t["igst_amount"], 0.0)
        self.assertEqual(t["gst_amount"], 450.0)
        self.assertEqual(t["grand_total"], 2950.0)

    def test_any_other_state_is_igst(self):
        t = compute_totals(self.ITEMS, state="Maharashtra", gst_rate=18)
        self.assertEqual(t["gst_type"], "IGST")
        self.assertEqual(t["igst_rate"], 18.0)
        self.assertEqual(t["igst_amount"], 450.0)
        self.assertEqual((t["cgst_amount"], t["sgst_amount"]), (0.0, 0.0))
        self.assertEqual(t["grand_total"], 2950.0)

    def test_cgst_plus_sgst_always_equals_the_gst_amount(self):
        """Derived from the halves, so a rounding rate can't make the
        printed lines disagree with the total."""
        for rate in GST_RATES:
            for items in ([{"qty": 1, "rate": 333.33}], [{"qty": 3, "rate": 1.11}], self.ITEMS):
                t = compute_totals(items, state="Karnataka", gst_rate=rate)
                self.assertEqual(money2(t["cgst_amount"] + t["sgst_amount"]), t["gst_amount"], (rate, items))
                self.assertEqual(money2(t["subtotal"] + t["gst_amount"]), t["grand_total"], (rate, items))

    def test_the_toggle_off_means_no_tax_at_all(self):
        t = compute_totals(self.ITEMS, state="Maharashtra", apply_gst=False)
        self.assertEqual(t["gst_type"], "NONE")
        self.assertEqual(t["gst_amount"], 0.0)
        self.assertEqual(t["grand_total"], t["subtotal"])
        self.assertEqual(t["grand_total"], 2500.0)

    def test_zero_percent_behaves_like_no_tax_but_stays_applied(self):
        t = compute_totals(self.ITEMS, state="Karnataka", gst_rate=0)
        self.assertEqual(t["gst_amount"], 0.0)
        self.assertEqual(t["grand_total"], 2500.0)

    def test_every_rate_in_manis_dropdown_is_accepted(self):
        for rate in (0, 5, 12, 18, 28):
            self.assertEqual(compute_totals(self.ITEMS, state="Karnataka", gst_rate=rate)["gst_rate"], float(rate))

    def test_an_off_list_rate_is_refused_in_plain_english(self):
        with self.assertRaises(InvalidGstRateError) as ctx:
            compute_totals(self.ITEMS, state="Karnataka", gst_rate=17.5)
        self.assertIn("must be one of", str(ctx.exception))

    def test_line_totals_are_recomputed_never_trusted_from_the_client(self):
        """A client-sent total is how an invoice ends up not adding up."""
        t = compute_totals([{"qty": 2, "rate": 1000, "total_price": 999999}], state="Karnataka")
        self.assertEqual(t["items"][0]["total_price"], 2000.0)
        self.assertEqual(t["subtotal"], 2000.0)

    def test_per_line_rounding_sums_to_the_subtotal(self):
        items = [{"qty": 3, "rate": 33.333}, {"qty": 7, "rate": 1.115}]
        t = compute_totals(items, state="Karnataka", gst_rate=18)
        self.assertEqual(money2(sum(i["total_price"] for i in t["items"])), t["subtotal"])

    def test_no_items_is_a_clean_zero_not_a_crash(self):
        t = compute_totals([], state="Karnataka", gst_rate=18)
        self.assertEqual((t["subtotal"], t["gst_amount"], t["grand_total"]), (0.0, 0.0, 0.0))
        self.assertEqual(t["grand_total_in_words"], "Rupees Zero Only")

    def test_the_words_come_back_with_the_totals(self):
        t = compute_totals([{"qty": 1, "rate": 100000}], state="Karnataka", apply_gst=False)
        self.assertEqual(t["grand_total_in_words"], "Rupees One Lakh Only")

    def test_an_unrecognised_state_falls_to_igst_not_to_karnataka(self):
        t = compute_totals(self.ITEMS, state="Atlantis", gst_rate=18)
        self.assertEqual(t["gst_type"], "IGST")


class TestGstinValidation(unittest.TestCase):
    # Our own GSTIN, from the quotation terms already in the repo.
    REAL = "29AADCP6488R1Z9"

    def test_a_blank_gstin_is_fine_because_it_is_optional(self):
        for raw in ("", "   ", None):
            self.assertEqual(validate_gstin(raw), ("", None))

    def test_a_real_gstin_passes_and_is_normalised(self):
        gstin, warning = validate_gstin("  29aadcp6488r1z9 ", state="Karnataka")
        self.assertEqual(gstin, self.REAL)
        self.assertIsNone(warning)

    def test_wrong_length_is_refused_with_the_count(self):
        with self.assertRaises(InvalidGstinError) as ctx:
            validate_gstin("29AADCP6488R1Z")
        self.assertIn("exactly 15", str(ctx.exception))

    def test_wrong_shape_is_refused_with_an_example(self):
        with self.assertRaises(InvalidGstinError) as ctx:
            validate_gstin("AAAADCP6488R1Z9")
        self.assertIn("29AADCP6488R1Z9", str(ctx.exception))

    def test_an_impossible_state_code_is_refused(self):
        with self.assertRaises(InvalidGstinError) as ctx:
            validate_gstin("99AADCP6488R1Z9")
        self.assertIn("not a valid Indian state code", str(ctx.exception))

    def test_a_wrong_check_digit_is_caught(self):
        with self.assertRaises(InvalidGstinError) as ctx:
            validate_gstin(self.REAL[:14] + ("0" if self.REAL[14] != "0" else "1"))
        self.assertIn("check digit", str(ctx.exception))

    def test_a_state_mismatch_warns_but_never_blocks(self):
        """A customer can be billed at a branch in another state — an
        invoice must not be refused over it."""
        gstin, warning = validate_gstin(self.REAL, state="Maharashtra")
        self.assertEqual(gstin, self.REAL)
        self.assertIsNotNone(warning)
        self.assertIn("Saved as entered", warning)

    def test_no_state_given_means_no_mismatch_warning(self):
        self.assertEqual(validate_gstin(self.REAL), (self.REAL, None))


if __name__ == "__main__":
    unittest.main()
