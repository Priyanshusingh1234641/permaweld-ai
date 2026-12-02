"""Quotation <-> Awarded <-> Sales linking (gap #2 from the status file).

Hermetic: every test builds PortalPaths.under(tmpdir) and writes its own
fixture stores, so data/quotations/quote_log.json, data/tenders.json,
data/awarded.json and data/sales_invoices.json are never read or written.
record_decision is patched throughout.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.portal.config import (  # noqa: E402
    STATUS_AWARDED,
    STATUS_DRAFT,
    PortalPaths,
    normalise_status,
)
from agent_core.portal.linking import (  # noqa: E402
    awarded_for_offer,
    find_offer,
    invoices_for_offer,
    offer_nos_owned_by,
    offer_options,
    record_chain,
    set_quotation_status,
)

QUOTE = {
    "quote_no": "Q-360/12/2026",
    "date": "2026-12-01",
    "category": "Product",
    "client_name": "JA Engineering",
    "client_addr": "Peenya Industrial Area",
    "client_city": "Bengaluru",
    "client_state": "Karnataka",
    "client_gstin": "29AADCP6488R1Z9",
    "grand_total": 118000,
    "status": "final",
    "saved_by": "desk2",
}

TENDER = {
    "offer_no": "PWL/OFF/2026/001",
    "date": "2026-11-20",
    "category": "Service",
    "client_name": "Hikal Limited",
    "address": "Bommasandra",
    "state": "Karnataka",
    "tender_value": 50000,
    "grand_total": 59000,
    "status": "Pending",
    "created_by_role": "desk2",
}


class LinkingCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.paths = PortalPaths.under(self.root)
        patcher = patch("agent_core.integrations.audit_log.record_decision")
        self.audit = patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, path: Path, records: list[dict]) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(records), encoding="utf-8")

    def read(self, path: Path) -> list[dict]:
        return json.loads(Path(path).read_text(encoding="utf-8"))


class TestStatusVocabulary(unittest.TestCase):
    def test_the_two_old_vocabularies_map_onto_one(self):
        """quotations used draft/final; tenders used Pending/Won/Lost."""
        self.assertEqual(normalise_status("draft"), "Draft")
        self.assertEqual(normalise_status("final"), "Final")
        self.assertEqual(normalise_status("Pending"), "Draft")
        self.assertEqual(normalise_status("Won"), "Awarded")
        self.assertEqual(normalise_status("Lost"), "Lost")
        self.assertEqual(normalise_status("Cancelled"), "Cancelled")
        self.assertEqual(normalise_status("canceled"), "Cancelled")

    def test_blank_or_unknown_falls_back_to_draft_not_shown_raw(self):
        for raw in (None, "", "   ", "something new"):
            self.assertEqual(normalise_status(raw), "Draft", raw)


class TestOfferDropdown(LinkingCase):
    def test_it_offers_both_quotations_and_tenders(self):
        self.write(self.paths.quote_log, [QUOTE])
        self.write(self.paths.tenders, [TENDER])
        numbers = {o["offer_no"]: o["source"] for o in offer_options(self.paths)}
        self.assertEqual(numbers, {"Q-360/12/2026": "quotation", "PWL/OFF/2026/001": "tender"})

    def test_each_option_carries_number_client_date_and_value(self):
        """Exactly what Mani's email says the dropdown must show."""
        self.write(self.paths.quote_log, [QUOTE])
        option = offer_options(self.paths)[0]
        self.assertEqual(option["offer_no"], "Q-360/12/2026")
        self.assertEqual(option["client_name"], "JA Engineering")
        self.assertEqual(option["date"], "2026-12-01")
        self.assertEqual(option["value"], 118000.0)
        self.assertEqual(option["category"], "Product")

    def test_it_also_carries_what_the_awarded_form_auto_fills(self):
        self.write(self.paths.quote_log, [QUOTE])
        option = offer_options(self.paths)[0]
        self.assertEqual(option["address"], "Peenya Industrial Area")
        self.assertEqual(option["city"], "Bengaluru")
        self.assertEqual(option["state"], "Karnataka")  # was NOT filled before

    def test_newest_first(self):
        self.write(self.paths.quote_log, [QUOTE])
        self.write(self.paths.tenders, [TENDER])
        self.assertEqual([o["offer_no"] for o in offer_options(self.paths)],
                         ["Q-360/12/2026", "PWL/OFF/2026/001"])

    def test_statuses_are_normalised_in_the_dropdown(self):
        self.write(self.paths.tenders, [TENDER])  # stored as "Pending"
        self.assertEqual(offer_options(self.paths)[0]["status"], "Draft")

    def test_numberless_and_missing_stores_are_skipped_not_crashed_on(self):
        self.write(self.paths.quote_log, [{"client_name": "No Number Co"}, QUOTE])
        self.assertEqual([o["offer_no"] for o in offer_options(self.paths)], ["Q-360/12/2026"])

    def test_no_stores_at_all_is_an_empty_list(self):
        self.assertEqual(offer_options(self.paths), [])

    def test_a_corrupt_store_does_not_take_the_dropdown_down(self):
        Path(self.paths.tenders).write_text("{ not json", encoding="utf-8")
        self.write(self.paths.quote_log, [QUOTE])
        self.assertEqual(len(offer_options(self.paths)), 1)


class TestFindOffer(LinkingCase):
    def test_it_finds_either_source(self):
        self.write(self.paths.quote_log, [QUOTE])
        self.write(self.paths.tenders, [TENDER])
        self.assertEqual(find_offer("Q-360/12/2026", self.paths)["source"], "quotation")
        self.assertEqual(find_offer("PWL/OFF/2026/001", self.paths)["source"], "tender")

    def test_a_real_quotation_wins_a_number_collision(self):
        """A quotation has a PDF — it is the more authoritative document."""
        self.write(self.paths.quote_log, [QUOTE])
        self.write(self.paths.tenders, [{**TENDER, "offer_no": "Q-360/12/2026"}])
        self.assertEqual(find_offer("Q-360/12/2026", self.paths)["source"], "quotation")

    def test_unknown_and_blank_return_none(self):
        self.write(self.paths.quote_log, [QUOTE])
        for raw in ("", "   ", "Q-999/12/2026", None):
            self.assertIsNone(find_offer(raw, self.paths), raw)


class TestSavingAnAwardSetsTheQuotationStatus(LinkingCase):
    def test_a_quotation_becomes_Awarded_so_past_quotations_shows_it(self):
        """The missing half of the feature: this used to write "Won" into
        tenders.json only, so quote_log.json never changed and Past
        Quotations never showed Awarded."""
        self.write(self.paths.quote_log, [QUOTE])
        touched = set_quotation_status("Q-360/12/2026", STATUS_AWARDED, actor="mani (desk2)", paths=self.paths)

        self.assertEqual(touched, ["quotation"])
        self.assertEqual(self.read(self.paths.quote_log)[0]["status"], "Awarded")

    def test_a_tender_becomes_Awarded_too(self):
        self.write(self.paths.tenders, [TENDER])
        touched = set_quotation_status("PWL/OFF/2026/001", STATUS_AWARDED, actor="mani", paths=self.paths)
        self.assertEqual(touched, ["tender"])
        self.assertEqual(self.read(self.paths.tenders)[0]["status"], "Awarded")

    def test_the_status_date_is_recorded(self):
        self.write(self.paths.quote_log, [QUOTE])
        set_quotation_status("Q-360/12/2026", STATUS_AWARDED, actor="mani", paths=self.paths, status_date="2026-12-03")
        self.assertEqual(self.read(self.paths.quote_log)[0]["status_date"], "2026-12-03")

    def test_other_records_are_left_alone(self):
        other = {**QUOTE, "quote_no": "Q-359/11/2026", "status": "final"}
        self.write(self.paths.quote_log, [QUOTE, other])
        set_quotation_status("Q-360/12/2026", STATUS_AWARDED, actor="mani", paths=self.paths)
        rows = {r["quote_no"]: r["status"] for r in self.read(self.paths.quote_log)}
        self.assertEqual(rows, {"Q-360/12/2026": "Awarded", "Q-359/11/2026": "final"})

    def test_an_unlinked_number_touches_nothing_and_says_so(self):
        """Reporting a link that does not exist would be a lie."""
        self.write(self.paths.quote_log, [QUOTE])
        self.assertEqual(set_quotation_status("Q-999/12/2026", STATUS_AWARDED, actor="mani", paths=self.paths), [])
        self.assertEqual(self.read(self.paths.quote_log)[0]["status"], "final")

    def test_setting_the_status_it_already_has_writes_nothing(self):
        self.write(self.paths.quote_log, [{**QUOTE, "status": "Awarded"}])
        self.assertEqual(set_quotation_status("Q-360/12/2026", STATUS_AWARDED, actor="mani", paths=self.paths), [])
        self.audit.assert_not_called()  # no audit noise for a no-op

    def test_the_status_change_is_audited_without_customer_data(self):
        self.write(self.paths.quote_log, [QUOTE])
        set_quotation_status("Q-360/12/2026", STATUS_AWARDED, actor="mani (desk2)", paths=self.paths)

        source, item_id, decision, actor = self.audit.call_args[0]
        self.assertEqual((source, item_id, decision, actor), ("quotation", "Q-360/12/2026", "status_changed", "mani (desk2)"))
        extra = self.audit.call_args[1]["extra"]
        self.assertEqual((extra["old_status"], extra["new_status"]), ("Final", "Awarded"))
        blob = repr(self.audit.call_args_list).lower()
        for leaked in ("ja engineering", "peenya", "29aadcp", "bengaluru"):
            self.assertNotIn(leaked, blob, leaked)

    def test_a_number_in_both_stores_updates_both(self):
        self.write(self.paths.quote_log, [QUOTE])
        self.write(self.paths.tenders, [{**TENDER, "offer_no": "Q-360/12/2026"}])
        touched = set_quotation_status("Q-360/12/2026", STATUS_AWARDED, actor="mani", paths=self.paths)
        self.assertEqual(touched, ["quotation", "tender"])


class TestRecordChain(LinkingCase):
    AWARD = {"offer_no": "Q-360/12/2026", "awarded_value": 118000, "po_no": "PO-1"}
    INVOICE = {"invoice_no": "PWL/INV/2026/001", "offer_no": "Q-360/12/2026", "grand_total": 59000}

    def test_the_full_chain_comes_back_in_one_call(self):
        self.write(self.paths.quote_log, [QUOTE])
        self.write(self.paths.awarded, [self.AWARD])
        self.write(self.paths.sales_invoices, [self.INVOICE, {**self.INVOICE, "invoice_no": "PWL/INV/2026/002"}])

        chain = record_chain("Q-360/12/2026", self.paths)
        self.assertEqual(chain["quotation"]["client_name"], "JA Engineering")
        self.assertEqual(chain["awarded"]["po_no"], "PO-1")
        self.assertEqual(chain["invoice_count"], 2)
        self.assertEqual(chain["invoice_total"], 118000.0)
        self.assertTrue(chain["is_awarded"])

    def test_a_quotation_with_no_award_yet_still_returns_the_full_shape(self):
        """So the panel never has to guess at missing keys."""
        self.write(self.paths.quote_log, [QUOTE])
        chain = record_chain("Q-360/12/2026", self.paths)
        self.assertIsNone(chain["awarded"])
        self.assertFalse(chain["is_awarded"])
        self.assertEqual(chain["invoices"], [])
        self.assertEqual(chain["invoice_count"], 0)
        self.assertEqual(chain["invoice_total"], 0.0)

    def test_an_entirely_unknown_number_is_an_empty_chain_not_an_error(self):
        chain = record_chain("Q-999/12/2026", self.paths)
        self.assertIsNone(chain["quotation"])
        self.assertIsNone(chain["awarded"])
        self.assertEqual(chain["invoices"], [])

    def test_awarded_and_invoice_lookups_work_standalone(self):
        self.write(self.paths.awarded, [self.AWARD])
        self.write(self.paths.sales_invoices, [self.INVOICE])
        self.assertEqual(awarded_for_offer("Q-360/12/2026", self.paths)["po_no"], "PO-1")
        self.assertEqual(len(invoices_for_offer("Q-360/12/2026", self.paths)), 1)
        self.assertIsNone(awarded_for_offer("nope", self.paths))
        self.assertEqual(invoices_for_offer("nope", self.paths), [])


class TestOfferNosOwnedByADesk(LinkingCase):
    def test_it_lists_only_that_desks_numbers(self):
        """Used to scope desk2's read-only view of Sales Invoices."""
        self.write(self.paths.quote_log, [QUOTE, {**QUOTE, "quote_no": "Q-350/10/2026", "saved_by": "desk1"}])
        self.write(self.paths.tenders, [TENDER])
        self.assertEqual(offer_nos_owned_by("desk2", self.paths), {"Q-360/12/2026", "PWL/OFF/2026/001"})
        self.assertEqual(offer_nos_owned_by("desk1", self.paths), {"Q-350/10/2026"})
        self.assertEqual(offer_nos_owned_by("desk4", self.paths), set())


if __name__ == "__main__":
    unittest.main()
