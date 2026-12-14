"""Awarded autofill + edit — Mani's bug report, 2026-12-14.

Two bugs, both reproduced here before they were fixed:

  1. Picking a quotation on the Award form filled HEADER fields only.
     Reported as "service line items are not populated"; measured, it
     affected BOTH categories — offer_options() never read the `items`
     array at all, so no line of any kind could reach the form.
  2. An awarded entry could not be edited after saving. There was no
     edit route; POST /tender/awarded refuses an existing entry unless
     the caller is md AND passes confirm_replace.

HERMETIC: every store is a per-test temporary directory via
PortalPaths.under(), the pattern CLAUDE.md requires so a test never
touches the real data/ stores. No network, no live service, no FastAPI
process, no write outside the temp dir. The fixtures are TEST
quotations; the real ones were only ever read, to confirm the item shape
these fixtures copy (all 111 of them share one: sn_no / product /
description / hsn / qty / uom / rate).
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agent_core.portal import MODULE_AWARDED
from agent_core.portal.config import PortalPaths
from agent_core.portal.linking import find_offer, offer_options
from agent_core.portal.permissions import can_write
from agent_core.portal.store import PortalStore

# The real stored shape, copied from the live quote log (read-only) —
# both categories use it; only the meanings differ.
SERVICE_ITEMS = [
    {"sn_no": 1, "product": "Energy Audit", "description": "Plant-wide energy audit", "hsn": "998346", "qty": "4", "uom": "Per Valve", "rate": "15000"},
    {"sn_no": 2, "product": "Safety Audit", "description": "Annual safety review", "hsn": "998346", "qty": "2", "uom": "Per Day", "rate": "12000"},
    {"sn_no": 3, "product": "AMC", "description": "Yearly maintenance contract", "hsn": "998719", "qty": "1", "uom": "Lump Sum", "rate": "16000"},
]
PRODUCT_ITEMS = [
    {"sn_no": 1, "product": "OMEGA 85 5KG", "description": "Welding alloy", "hsn": "83119000", "qty": "10", "uom": "KG", "rate": "4000"},
    {"sn_no": 2, "product": "MAGNA 303", "description": "Electrode", "hsn": "83119000", "qty": "5", "uom": "NOS", "rate": "2000"},
]


def _quote(number: str, category: str, items: list[dict], total: float) -> dict:
    return {
        "quote_no": number,
        "date": "2026-12-14",
        "category": category,
        "client": f"Test {category} Client",
        "client_addr": "1 Test Road",
        "client_city": "Bengaluru",
        "client_state": "Karnataka",
        "client_gstin": "29TESTX0000X1Z0",
        "grand_total": total,
        "status": "Final",
        "saved_by": "desk2",
        "items": items,
    }


class _PortalTest(unittest.TestCase):
    """A complete, isolated set of portal stores per test."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.paths = PortalPaths.under(Path(self._tmp.name))
        self.paths.quote_log.parent.mkdir(parents=True, exist_ok=True)
        for path in (self.paths.tenders, self.paths.awarded, self.paths.sales_invoices):
            path.write_text("[]", encoding="utf-8")
        self.paths.quote_log.write_text("[]", encoding="utf-8")

    def seed_quotes(self, *quotes: dict) -> None:
        self.paths.quote_log.write_text(json.dumps(list(quotes), indent=2), encoding="utf-8")

    def option(self, number: str) -> dict:
        found = next((o for o in offer_options(self.paths) if o["offer_no"] == number), None)
        self.assertIsNotNone(found, f"{number} is not in the offer options")
        return found  # type: ignore[return-value]

    def store(self) -> PortalStore:
        return PortalStore(module=MODULE_AWARDED, path=self.paths.awarded, key_field="offer_no", label="Awarded entry")


# ---------------------------------------------------------------------------
# Bug 1 — the autofill
# ---------------------------------------------------------------------------
class TestServiceOnlyQuotation(_PortalTest):
    """The case Mani reported."""

    def setUp(self):
        super().setUp()
        self.seed_quotes(_quote("TEST-SVC-001", "Service", SERVICE_ITEMS, 118000))

    def test_every_service_line_reaches_the_form(self):
        items = self.option("TEST-SVC-001")["items"]
        self.assertEqual(len(items), 3, "all three service lines must come across, not just the first")
        self.assertEqual([i["product"] for i in items], ["Energy Audit", "Safety Audit", "AMC"])

    def test_the_description_is_carried(self):
        items = self.option("TEST-SVC-001")["items"]
        self.assertEqual(items[0]["description"], "Plant-wide energy audit")
        self.assertEqual(items[2]["description"], "Yearly maintenance contract")

    def test_the_sac_code_is_carried(self):
        """SAC lives in the quotation's `hsn` field — the same field a
        product line uses for HSN. Surfaced as hsn_sac so neither side
        has to know that."""
        items = self.option("TEST-SVC-001")["items"]
        self.assertEqual([i["hsn_sac"] for i in items], ["998346", "998346", "998719"])

    def test_quantity_rate_and_the_service_unit_are_carried(self):
        items = self.option("TEST-SVC-001")["items"]
        self.assertEqual([i["qty"] for i in items], ["4", "2", "1"])
        self.assertEqual([i["rate"] for i in items], ["15000", "12000", "16000"])
        self.assertEqual([i["uom"] for i in items], ["Per Valve", "Per Day", "Lump Sum"])

    def test_the_line_amount_is_computed_from_the_carried_figures(self):
        items = self.option("TEST-SVC-001")["items"]
        self.assertEqual([i["amount"] for i in items], [60000.0, 24000.0, 16000.0])

    def test_find_offer_carries_them_too(self):
        """find_offer is documented as "the record the Awarded form
        auto-fills from" — it must not be the one path that drops them."""
        self.assertEqual(len(find_offer("TEST-SVC-001", self.paths)["items"]), 3)


class TestProductOnlyQuotation(_PortalTest):
    """Mani assumed product lines already worked. They did not — this
    pins that they do now."""

    def setUp(self):
        super().setUp()
        self.seed_quotes(_quote("TEST-PRD-001", "Product", PRODUCT_ITEMS, 59000))

    def test_every_product_line_reaches_the_form(self):
        items = self.option("TEST-PRD-001")["items"]
        self.assertEqual(len(items), 2)
        self.assertEqual([i["product"] for i in items], ["OMEGA 85 5KG", "MAGNA 303"])

    def test_the_hsn_code_and_unit_are_carried(self):
        items = self.option("TEST-PRD-001")["items"]
        self.assertEqual([i["hsn_sac"] for i in items], ["83119000", "83119000"])
        self.assertEqual([i["uom"] for i in items], ["KG", "NOS"])


class TestMixedQuotationSet(_PortalTest):
    """Both categories present at once — each option must carry its own
    lines and never another option's."""

    def setUp(self):
        super().setUp()
        self.seed_quotes(
            _quote("TEST-SVC-001", "Service", SERVICE_ITEMS, 118000),
            _quote("TEST-PRD-001", "Product", PRODUCT_ITEMS, 59000),
        )

    def test_each_option_carries_only_its_own_lines(self):
        self.assertEqual(len(self.option("TEST-SVC-001")["items"]), 3)
        self.assertEqual(len(self.option("TEST-PRD-001")["items"]), 2)

    def test_the_two_categories_are_not_crossed(self):
        self.assertEqual(self.option("TEST-SVC-001")["category"], "Service")
        self.assertEqual(self.option("TEST-PRD-001")["category"], "Product")
        self.assertNotIn("OMEGA 85 5KG", [i["product"] for i in self.option("TEST-SVC-001")["items"]])


class TestAutofillEdgeCases(_PortalTest):
    def test_a_quotation_with_no_items_gives_an_empty_list_not_a_missing_key(self):
        """The form reads option.items unconditionally; a missing key
        would be a crash, and a fabricated line would be worse."""
        self.seed_quotes(_quote("TEST-EMPTY", "Product", [], 0))
        self.assertEqual(self.option("TEST-EMPTY")["items"], [])

    def test_a_non_numeric_quantity_is_kept_verbatim_and_amounts_to_nothing(self):
        """"1 Lot" is a real thing a desk types. It must not become 0,
        and it must not produce a zero-rupee line amount."""
        self.seed_quotes(_quote("TEST-LOT", "Service", [
            {"sn_no": 1, "product": "AMC", "description": "Annual", "hsn": "998719", "qty": "1 Lot", "uom": "Lump Sum", "rate": "50000"},
        ], 59000))
        item = self.option("TEST-LOT")["items"][0]
        self.assertEqual(item["qty"], "1 Lot")
        self.assertIsNone(item["amount"], "an unparseable quantity must not yield a figure")

    def test_a_missing_serial_number_is_filled_by_position(self):
        self.seed_quotes(_quote("TEST-NOSN", "Product", [
            {"product": "OMEGA", "description": "x", "hsn": "1", "qty": "1", "uom": "KG", "rate": "1"},
            {"product": "MAGNA", "description": "y", "hsn": "2", "qty": "2", "uom": "KG", "rate": "2"},
        ], 100))
        self.assertEqual([i["sn_no"] for i in self.option("TEST-NOSN")["items"]], [1, 2])

    def test_a_malformed_items_value_does_not_break_the_dropdown(self):
        """A corrupt record must not take the whole Awarded screen down."""
        quote = _quote("TEST-BAD", "Product", [], 100)
        quote["items"] = "not a list"
        self.seed_quotes(quote)
        self.assertEqual(self.option("TEST-BAD")["items"], [])

    def test_a_non_dict_line_is_skipped_rather_than_crashing(self):
        quote = _quote("TEST-BAD2", "Product", [], 100)
        quote["items"] = [None, {"product": "OMEGA", "qty": "1", "rate": "1", "hsn": "", "uom": "KG", "description": ""}]
        self.seed_quotes(quote)
        self.assertEqual(len(self.option("TEST-BAD2")["items"]), 1)


# ---------------------------------------------------------------------------
# Bug 2 — editing an awarded entry
# ---------------------------------------------------------------------------
class TestWhoMayEditAnAwardedEntry(_PortalTest):
    def _create(self) -> None:
        self.store().create(
            {"offer_no": "TEST-SVC-001", "category": "Service", "client_name": "Test Service Client",
             "awarded_value": 118000, "po_no": "PO-1", "po_date": "2026-12-14"},
            role="desk2", actor="desk2 (desk2) - Mani",
        )

    def test_desk2_can_edit(self):
        """The bug. desk2 owns this module and could not correct its own
        entry."""
        self._create()
        updated = self.store().update("TEST-SVC-001", {"po_no": "PO-2", "awarded_value": 125000},
                                      role="desk2", actor="desk2 (desk2) - Mani")
        self.assertEqual(updated["po_no"], "PO-2")
        self.assertEqual(updated["awarded_value"], 125000)

    def test_md_can_edit(self):
        self._create()
        updated = self.store().update("TEST-SVC-001", {"po_no": "PO-MD"}, role="md", actor="md - Priyanshu")
        self.assertEqual(updated["po_no"], "PO-MD")

    def test_every_other_desk_is_refused(self):
        self._create()
        for role in ("desk1", "desk3", "desk4"):
            with self.subTest(role=role):
                with self.assertRaises(Exception, msg=f"{role} must not be able to edit an award"):
                    self.store().update("TEST-SVC-001", {"po_no": "HACKED"}, role=role, actor=role)
        # And nothing was written by any of those attempts.
        self.assertEqual(self.store().get("TEST-SVC-001", role="md")["po_no"], "PO-1")

    def test_the_permission_matrix_and_the_code_agree(self):
        self.assertTrue(can_write(MODULE_AWARDED, "md"))
        self.assertTrue(can_write(MODULE_AWARDED, "desk2"))
        for role in ("desk1", "desk3", "desk4"):
            self.assertFalse(can_write(MODULE_AWARDED, role), role)


class TestEditIsAudited(_PortalTest):
    """Every edit writes an append-only audit entry with old -> new."""

    def setUp(self):
        super().setUp()
        self.recorded: list[dict] = []

        import agent_core.integrations.audit_log as audit_log

        def fake_record(module, key, action, actor, extra=None):
            self.recorded.append({"module": module, "key": key, "action": action, "actor": actor, "extra": extra or {}})

        self._real = audit_log.record_decision
        audit_log.record_decision = fake_record
        self.addCleanup(lambda: setattr(audit_log, "record_decision", self._real))

        self.store().create(
            {"offer_no": "TEST-SVC-001", "category": "Service", "client_name": "Test Service Client",
             "awarded_value": 118000, "po_no": "PO-1", "po_date": "2026-12-14"},
            role="desk2", actor="desk2 (desk2) - Mani",
        )
        self.recorded.clear()

    def test_an_edit_records_an_updated_action_with_the_real_actor(self):
        self.store().update("TEST-SVC-001", {"awarded_value": 125000}, role="desk2", actor="desk2 (desk2) - Mani")
        self.assertEqual(len(self.recorded), 1)
        entry = self.recorded[0]
        self.assertEqual(entry["action"], "updated")
        self.assertEqual(entry["key"], "TEST-SVC-001")
        self.assertEqual(entry["actor"], "desk2 (desk2) - Mani")

    def test_the_old_and_new_value_are_both_recorded(self):
        self.store().update("TEST-SVC-001", {"awarded_value": 125000}, role="desk2", actor="desk2 (desk2) - Mani")
        extra = self.recorded[0]["extra"]
        self.assertEqual(extra["old_awarded_value"], 118000)
        self.assertEqual(extra["new_awarded_value"], 125000)

    def test_the_changed_field_names_are_recorded(self):
        self.store().update("TEST-SVC-001", {"po_no": "PO-2"}, role="desk2", actor="desk2 (desk2) - Mani")
        self.assertIn("po_no", self.recorded[0]["extra"]["changed_fields"])

    def test_each_edit_appends_rather_than_replacing_the_previous_one(self):
        self.store().update("TEST-SVC-001", {"awarded_value": 120000}, role="desk2", actor="desk2 (desk2) - Mani")
        self.store().update("TEST-SVC-001", {"awarded_value": 125000}, role="md", actor="md - Priyanshu")
        self.assertEqual(len(self.recorded), 2, "the second edit must not overwrite the first entry")
        self.assertEqual(self.recorded[0]["extra"]["new_awarded_value"], 120000)
        self.assertEqual(self.recorded[1]["extra"]["old_awarded_value"], 120000)
        self.assertEqual(self.recorded[1]["extra"]["new_awarded_value"], 125000)

    def test_customer_identity_never_reaches_the_permanent_log(self):
        """The log is permanent and hash-chained; client name, address and
        the line items are deliberately excluded from it."""
        self.store().update(
            "TEST-SVC-001",
            {"client_name": "A Real Customer Name", "address": "A real street", "items": SERVICE_ITEMS},
            role="desk2", actor="desk2 (desk2) - Mani",
        )
        blob = json.dumps(self.recorded)
        self.assertNotIn("A Real Customer Name", blob)
        self.assertNotIn("A real street", blob)
        self.assertNotIn("Energy Audit", blob)
        # The field NAMES are still recorded, so the change is visible.
        self.assertIn("client_name", self.recorded[0]["extra"]["changed_fields"])


class TestEditPreservesOwnershipAndLines(_PortalTest):
    def setUp(self):
        super().setUp()
        self.store().create(
            {"offer_no": "TEST-SVC-001", "category": "Service", "client_name": "Test Service Client",
             "awarded_value": 118000, "po_no": "PO-1", "po_date": "2026-12-14",
             "items": [dict(i) for i in SERVICE_ITEMS]},
            role="desk2", actor="desk2 (desk2) - Mani",
        )

    def test_an_edit_by_md_does_not_steal_ownership(self):
        updated = self.store().update("TEST-SVC-001", {"po_no": "PO-2"}, role="md", actor="md - Priyanshu")
        self.assertEqual(updated["created_by"], "desk2 (desk2) - Mani")
        self.assertEqual(updated["last_edited_by"], "md - Priyanshu")

    def test_line_items_survive_an_edit_that_does_not_mention_them(self):
        """A partial edit must not wipe the lines the autofill brought in."""
        updated = self.store().update("TEST-SVC-001", {"po_no": "PO-2"}, role="desk2", actor="desk2 (desk2) - Mani")
        self.assertEqual(len(updated["items"]), 3)

    def test_line_items_can_themselves_be_edited(self):
        changed = [dict(i) for i in SERVICE_ITEMS]
        changed[0]["qty"] = "6"
        updated = self.store().update("TEST-SVC-001", {"items": changed}, role="desk2", actor="desk2 (desk2) - Mani")
        self.assertEqual(updated["items"][0]["qty"], "6")
        self.assertEqual(len(updated["items"]), 3)

    def test_editing_a_record_that_does_not_exist_is_refused(self):
        from agent_core.portal.store import RecordNotFoundError

        with self.assertRaises(RecordNotFoundError):
            self.store().update("NO-SUCH-OFFER", {"po_no": "X"}, role="desk2", actor="desk2 (desk2) - Mani")


# ---------------------------------------------------------------------------
# The contract between the matrix, Express and the store
# ---------------------------------------------------------------------------
class TestPermissionsContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.contract = json.loads((root / "docs" / "permissions_matrix.json").read_text(encoding="utf-8"))
        cls.express = (root / "server" / "src" / "routes" / "tender.routes.ts").read_text(encoding="utf-8")

    def test_the_matrix_records_who_may_edit(self):
        block = self.contract["awarded_edit"]
        self.assertEqual(sorted(block["may_edit"]), ["desk2", "md"])
        self.assertTrue(block["audited"])
        self.assertTrue(block["replace_is_md_only"])

    def test_may_edit_matches_the_real_store_gate(self):
        for role in self.contract["awarded_edit"]["may_edit"]:
            self.assertTrue(can_write(MODULE_AWARDED, role), role)
        for role in self.contract["awarded_edit"]["may_not_edit"]:
            self.assertFalse(can_write(MODULE_AWARDED, role), role)

    def test_may_edit_matches_the_awarded_write_cell_in_the_access_matrix(self):
        """`awarded_edit` must not quietly widen what `access` already
        says — an edit is a write, nothing more."""
        writers = sorted(r for r, cells in self.contract["access"].items() if cells.get("awarded") == "write")
        self.assertEqual(sorted(self.contract["awarded_edit"]["may_edit"]), writers)

    def test_express_exposes_a_put_route_behind_the_tender_desk_gate(self):
        self.assertIn('router.put("/awarded/:offerNo", tenderDeskOnly', self.express)

    def test_the_express_gate_is_exactly_md_and_desk2(self):
        self.assertIn('const tenderDeskOnly = requireRole("md", "desk2");', self.express)

    def test_the_put_route_never_trusts_a_role_from_the_body(self):
        put_block = self.express.split('router.put("/awarded/:offerNo"')[1].split("});")[0]
        self.assertIn("acting_role: req.user!.role", put_block)
        self.assertIn("actor: actorOf(req)", put_block)


if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------------------------
# Follow-up, 2026-12-14 — Mani's Q-007 screenshot, reviewed after the fix
# above landed. Three things that fix did NOT cover, each pinned here.
#
# Q-007's real shape was read (read-only) from the live quote log to write
# these: it carries an EMPTY `items` array and NO `category` key at all.
# The fixtures copy that shape with synthetic parties and figures - the
# real name and amount stay out of this file, which is committed.
# ---------------------------------------------------------------------------
def _quote_without_items(number: str) -> dict:
    """Q-007's shape: no line items, and no `category` key whatsoever.
    5 of the 111 real quotations have empty items; 9 state no category."""
    quote = _quote(number, "Service", [], 21000)
    quote["items"] = []
    del quote["category"]
    return quote


class TestAQuotationThatCarriesNoLines(_PortalTest):
    """Mani's screenshot was this case, not the multi-line one. The
    autofill fix cannot fill "3. Product details" here because the
    quotation holds nothing to fill it from - so the form must end up
    EMPTY, never populated with a plausible-looking default."""

    def setUp(self):
        super().setUp()
        self.seed_quotes(_quote_without_items("TEST-NOITEMS-007"))

    def test_the_option_still_appears_in_the_dropdown(self):
        self.assertEqual(self.option("TEST-NOITEMS-007")["offer_no"], "TEST-NOITEMS-007")

    def test_it_carries_an_empty_item_list_not_a_missing_key(self):
        option = self.option("TEST-NOITEMS-007")
        self.assertIn("items", option)
        self.assertEqual(option["items"], [])

    def test_the_category_falls_back_to_product(self):
        # Unchanged behaviour, pinned so the fallback cannot move silently.
        self.assertEqual(self.option("TEST-NOITEMS-007")["category"], "Product")

    def test_but_the_fallback_is_reported_as_a_fallback(self):
        # The new half: the form must be able to tell a stated category
        # from a defaulted one, instead of preselecting Product with the
        # same confidence either way.
        self.assertIs(self.option("TEST-NOITEMS-007")["category_stated"], False)


class TestCategoryProvenance(_PortalTest):
    def setUp(self):
        super().setUp()
        self.seed_quotes(
            _quote("TEST-SVC-900", "Service", SERVICE_ITEMS, 118000),
            _quote("TEST-PRD-900", "Product", PRODUCT_ITEMS, 50000),
            _quote_without_items("TEST-BLANK-900"),
        )

    def test_a_stated_category_is_flagged_as_stated(self):
        self.assertIs(self.option("TEST-SVC-900")["category_stated"], True)
        self.assertEqual(self.option("TEST-SVC-900")["category"], "Service")
        self.assertIs(self.option("TEST-PRD-900")["category_stated"], True)

    def test_a_whitespace_only_category_counts_as_unstated(self):
        quote = _quote("TEST-WS-900", "Service", PRODUCT_ITEMS, 1000)
        quote["category"] = "   "
        self.seed_quotes(quote)
        option = self.option("TEST-WS-900")
        self.assertEqual(option["category"], "Product")
        self.assertIs(option["category_stated"], False)

    def test_every_option_carries_the_flag(self):
        # Never a missing key, so the form does not have to guard for it.
        for option in offer_options(self.paths):
            self.assertIn("category_stated", option, option["offer_no"])


class TestQuantityAndRateMatchTheQuotationDocument(_PortalTest):
    """The live quote log stores qty and rate as JSON NUMBERS on most
    records (8.0, 77169.0). str() on those gives "8.0"/"77169.0", so the
    autofill was putting a figure on the Award form that does not match
    the quotation PDF it was copied from."""

    def _items_of(self, *lines: dict) -> list[dict]:
        self.seed_quotes(_quote("TEST-NUM-001", "Service", list(lines), 1000))
        return self.option("TEST-NUM-001")["items"]

    def test_a_whole_number_loses_the_float_tail(self):
        items = self._items_of({"product": "Survey", "qty": 8.0, "uom": "Per Valve", "rate": 77169.0, "hsn": "9987"})
        self.assertEqual(items[0]["qty"], "8")
        self.assertEqual(items[0]["rate"], "77169")

    def test_a_genuine_fraction_is_kept(self):
        items = self._items_of({"product": "Survey", "qty": 2.5, "uom": "Per Day", "rate": 1500.75, "hsn": "9987"})
        self.assertEqual(items[0]["qty"], "2.5")
        self.assertEqual(items[0]["rate"], "1500.75")

    def test_free_text_is_still_verbatim(self):
        items = self._items_of({"product": "Survey", "qty": "1 Lot", "uom": "Lump Sum", "rate": "", "hsn": "9987"})
        self.assertEqual(items[0]["qty"], "1 Lot")
        self.assertEqual(items[0]["rate"], "")

    def test_a_zero_quantity_is_not_swallowed(self):
        # `str(x or "")` turned a real stored 0 into "", which reads as
        # "the quotation did not say" rather than "it said zero".
        items = self._items_of({"product": "Survey", "qty": 0, "uom": "NOS", "rate": 0, "hsn": "9987"})
        self.assertEqual(items[0]["qty"], "0")
        self.assertEqual(items[0]["rate"], "0")

    def test_the_computed_amount_is_unaffected(self):
        items = self._items_of({"product": "Survey", "qty": 8.0, "uom": "Per Valve", "rate": 77169.0, "hsn": "9987"})
        self.assertEqual(items[0]["amount"], 617352.0)


class TestServiceUnitsSurviveVerbatim(_PortalTest):
    """A real service quotation's unit is "Per Valve"/"Per Day"/"Lump
    Sum"/"Per Point" - none of which are in AWARDED_UNIT_OPTIONS. The
    data layer must not round them to a product unit."""

    def setUp(self):
        super().setUp()
        self.seed_quotes(_quote("TEST-SVC-UOM", "Service", SERVICE_ITEMS, 118000))

    def test_each_line_keeps_its_own_off_list_unit(self):
        units = [item["uom"] for item in self.option("TEST-SVC-UOM")["items"]]
        self.assertEqual(units, ["Per Valve", "Per Day", "Lump Sum"])

    def test_a_missing_unit_stays_empty_rather_than_defaulting(self):
        self.seed_quotes(_quote("TEST-NOUOM", "Product", [{"product": "Alloy", "qty": "4", "rate": "100", "hsn": "8311"}], 400))
        self.assertEqual(self.option("TEST-NOUOM")["items"][0]["uom"], "")
