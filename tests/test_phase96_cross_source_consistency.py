"""Phase 96 — JARVIS Cross-Source Data Consistency & Reconciliation.

Audit finding: agent_core/stock_intelligence/stock_reconciliation.py::
build_stock_reconciliation() already exists (Smart Features Phase 4,
already extensively tested in test_smart_phase4_stock_intelligence.py)
and was already computed by get_current_stock_intelligence() for the
real /stock-intelligence page, but was never forwarded to Claude. This
phase's ONE code change: agent_core/llm/tools.py's
tool_get_inventory_intelligence now also returns it (bounded to the top
5 discrepancies) — no new calculation, no second reconciliation engine.
For outstanding, get_customer_360's own pre-existing
outstanding_history_caveat already explains the one well-known
different-figures case, reused by reference. Everything else is new
system-prompt guidance over Claude's own judgment comparing two already-
real tool results — never a new deterministic cross-tool diff engine.

Tests here do NOT re-verify build_stock_reconciliation()'s own
correctness (already covered); they verify the TOOL-layer exposure,
bounding, RBAC, and the new prompt guidance. No test makes a real
Anthropic API call, and none modifies operational data.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fastapi_service"))

import unittest

from agent_core.llm import tools as llm_tools
from agent_core.llm.system_prompt import BASE_SYSTEM_PROMPT, build_system_prompt


def _fake_stock_result(reconciliation=None):
    return {
        "status": "OBSERVED",
        "products": [],
        "health_summary": {},
        "alerts": [],
        "reorder_recommendations": {},
        "reconciliation": reconciliation,
    }


# ===========================================================================
# A. tool_get_inventory_intelligence now exposes the EXISTING
# reconciliation field — registration/schema/RBAC untouched, data flows
# through unchanged.
# ===========================================================================
class TestInventoryToolExposesExistingReconciliation(unittest.TestCase):
    def test_reconciliation_field_is_forwarded_unchanged_when_present(self):
        fake_reconciliation = {
            "data_quality": "real",
            "note": "This check compares the entered Balance against Opening minus Verified Dispatched.",
            "products_checked": 10,
            "matched_count": 8,
            "discrepancy_count": 2,
            "unavailable_for_check_count": 0,
            "discrepancies": [
                {"product": "Omega 99", "expected_stock": 50.0, "actual_current_stock": 70.0, "difference": 20.0, "status": "DISCREPANCY DETECTED"},
                {"product": "Omega 88", "expected_stock": 10.0, "actual_current_stock": 5.0, "difference": -5.0, "status": "DISCREPANCY DETECTED"},
            ],
        }
        with patch("agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence", return_value=_fake_stock_result(fake_reconciliation)):
            result = llm_tools.tool_get_inventory_intelligence({}, "md")
        self.assertEqual(result["reconciliation"]["data_quality"], "real")
        self.assertEqual(result["reconciliation"]["discrepancy_count"], 2)
        self.assertEqual(len(result["reconciliation"]["discrepancies"]), 2)
        # The real, unaltered figures — never overwritten or "reconciled".
        self.assertEqual(result["reconciliation"]["discrepancies"][0]["actual_current_stock"], 70.0)
        self.assertEqual(result["reconciliation"]["discrepancies"][0]["expected_stock"], 50.0)

    def test_reconciliation_is_bounded_to_five_discrepancies_never_the_full_fifty(self):
        many_discrepancies = [{"product": f"Product {i}", "expected_stock": 0.0, "actual_current_stock": float(i), "difference": float(i), "status": "DISCREPANCY DETECTED"} for i in range(1, 21)]
        fake_reconciliation = {"data_quality": "real", "note": "x", "products_checked": 20, "matched_count": 0, "discrepancy_count": 20, "unavailable_for_check_count": 0, "discrepancies": many_discrepancies}
        with patch("agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence", return_value=_fake_stock_result(fake_reconciliation)):
            result = llm_tools.tool_get_inventory_intelligence({}, "md")
        self.assertEqual(len(result["reconciliation"]["discrepancies"]), 5)
        # The real discrepancy_count (20) is still honestly reported even
        # though only 5 example rows are shown.
        self.assertEqual(result["reconciliation"]["discrepancy_count"], 20)

    def test_a_fully_matched_reconciliation_reports_zero_discrepancies_honestly(self):
        fake_reconciliation = {"data_quality": "real", "note": "x", "products_checked": 5, "matched_count": 5, "discrepancy_count": 0, "unavailable_for_check_count": 0, "discrepancies": []}
        with patch("agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence", return_value=_fake_stock_result(fake_reconciliation)):
            result = llm_tools.tool_get_inventory_intelligence({}, "md")
        self.assertEqual(result["reconciliation"]["discrepancy_count"], 0)
        self.assertEqual(result["reconciliation"]["discrepancies"], [])

    def test_missing_reconciliation_data_reports_data_not_available_never_crashes(self):
        with patch("agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence", return_value=_fake_stock_result(None)):
            result = llm_tools.tool_get_inventory_intelligence({}, "md")
        self.assertIsNone(result["reconciliation"])

    def test_a_result_with_no_reconciliation_key_at_all_degrades_gracefully(self):
        # The exact legacy fixture shape test_phase75_action_navigation.py
        # already uses (no "reconciliation" key present at all) must
        # still work — regression for this phase's own change.
        legacy_fixture = {"status": "OBSERVED", "products": [], "health_summary": {}, "alerts": [], "reorder_recommendations": []}
        with patch("agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence", return_value=legacy_fixture):
            result = llm_tools.tool_get_inventory_intelligence({}, "md")
        self.assertIsNone(result["reconciliation"])
        self.assertIn("data_freshness", result)  # existing behavior still intact

    def test_product_scoped_lookup_path_is_unaffected_by_the_new_field(self):
        fake_result = {"status": "OBSERVED", "products": [{"product": "Omega Paste", "current_stock": 10}], "reconciliation": {"data_quality": "real"}}
        with patch("agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence", return_value=fake_result):
            result = llm_tools.tool_get_inventory_intelligence({"product_name": "Omega"}, "md")
        self.assertNotIn("reconciliation", result)  # the product-scoped branch's own shape, unchanged

    def test_unauthorized_role_never_reaches_reconciliation_logic_at_all(self):
        from agent_core.stock_intelligence.stock_intelligence_service import UnauthorizedStockIntelligenceError

        with patch("agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence", side_effect=UnauthorizedStockIntelligenceError("nope")):
            result = llm_tools.tool_get_inventory_intelligence({}, "desk1")
        self.assertEqual(result["status"], "UNAUTHORIZED")
        self.assertNotIn("reconciliation", result)

    def test_ui_action_and_data_freshness_are_still_present_regression(self):
        with patch("agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence", return_value=_fake_stock_result({"data_quality": "real"})):
            result = llm_tools.tool_get_inventory_intelligence({}, "md")
        self.assertEqual(result["ui_action"], {"type": "OPEN_STOCK", "parameters": {}, "risk_level": "READ_ONLY"})
        self.assertIn("data_freshness", result)

    def test_rbac_and_schema_registration_are_unchanged(self):
        self.assertEqual(llm_tools.TOOL_ROLE_REQUIREMENTS["get_inventory_intelligence"], ("md", "desk4"))
        schema = next(s for s in llm_tools.TOOL_SCHEMAS if s["name"] == "get_inventory_intelligence")
        self.assertIn("reconciliation", schema["description"])
        self.assertIn("product_name", schema["input_schema"]["properties"])

    def test_no_new_tool_was_added_for_consistency_checking(self):
        # Phase 96 adds exactly zero new tools — same TOOL_SCHEMAS length
        # family as before, just one tool's richer response.
        names = {s["name"] for s in llm_tools.TOOL_SCHEMAS}
        self.assertIn("get_inventory_intelligence", names)
        self.assertNotIn("get_reconciliation", names)
        self.assertNotIn("check_consistency", names)


# ===========================================================================
# B. System-prompt guidance — pure string checks.
# ===========================================================================
class TestConsistencyCheckSystemPromptGuidance(unittest.TestCase):
    def test_prompt_names_the_example_trigger_phrases(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        for phrase in (
            "check whether figures match", "why two figures differ", "verify a briefing's numbers",
            "whether inventory numbers are consistent", "which source is reporting a different value",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, lowered)

    def test_prompt_references_the_existing_stock_reconciliation_field_by_name(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("get_inventory_intelligence's own reconciliation field", lowered)
        self.assertIn("report matched/discrepancy_detected/data_not_available honestly", lowered)

    def test_prompt_forbids_declaring_a_stock_discrepancy_automatically_wrong(self):
        self.assertIn("a discrepancy there does not necessarily mean either figure is wrong", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_references_the_existing_outstanding_history_caveat_by_name(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("outstanding_history_caveat", lowered)
        self.assertIn("cite that existing explanation and call get_outstanding_intelligence again", lowered)

    def test_prompt_forbids_comparing_incompatible_figures(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("only compare them when their reporting period, business scope, units, and definitions are genuinely compatible", lowered)
        self.assertIn("say the comparison is not meaningful rather than calling it a discrepancy", lowered)

    def test_prompt_specifies_the_required_seven_part_structure(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("the two or more conflicting observations themselves", lowered)
        self.assertIn("which tool each one came from", lowered)
        self.assertIn("their reporting period and data freshness where available", lowered)
        self.assertIn("a plausible, non-committal reason they may differ", lowered)
        self.assertIn("whether this is a confirmed mismatch or only a suspected one", lowered)
        self.assertIn("what additional information would help resolve it", lowered)
        self.assertIn("one recommended next step", lowered)

    def test_prompt_forbids_inventing_a_tolerance_or_reconciled_figure(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("never invent a tolerance, a reconciled figure, or a source record that was not actually returned by a tool", lowered)

    def test_prompt_forbids_silently_picking_a_correct_source(self):
        self.assertIn("never silently normalize, overwrite, or pick one source as simply correct", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_allows_an_honest_inconclusive_verdict(self):
        self.assertIn("say the comparison is inconclusive rather than guessing either way", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_forbids_repeating_the_same_discrepancy(self):
        self.assertIn("do not repeat the same unresolved discrepancy more than once in the same answer", BASE_SYSTEM_PROMPT.lower())

    def test_prompt_reuses_phase95_unverified_entity_rule_by_reference(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("a customer or document name that only appears inside an aggregate finding is still not a verified identity for this purpose either", lowered)

    def test_prompt_states_consistency_checks_are_read_only_and_never_bypass_confirmation_or_kill_switch(self):
        lowered = BASE_SYSTEM_PROMPT.lower()
        self.assertIn("a consistency check is always read-only", lowered)
        self.assertIn("every existing confirmation and kill switch protection for an actually consequential tool remains completely unchanged", lowered)

    def test_guidance_present_for_both_text_and_voice_channels(self):
        for channel in ("text", "voice"):
            prompt = build_system_prompt("md", channel=channel)
            self.assertIn("reconciliation field", prompt.lower())

    def test_existing_phase_90_through_95_paragraphs_are_untouched_regression(self):
        self.assertIn("record_task_progress", BASE_SYSTEM_PROMPT)
        self.assertIn("RETRY_LIMIT_REACHED", BASE_SYSTEM_PROMPT)
        self.assertIn("get_daily_briefing", BASE_SYSTEM_PROMPT)
        self.assertIn("get_business_intelligence", BASE_SYSTEM_PROMPT)
        self.assertIn("tell me more about this", BASE_SYSTEM_PROMPT.lower())
        self.assertIn("The first call to control_automation never changes anything", BASE_SYSTEM_PROMPT)
        self.assertIn("OBSERVED FACTS", BASE_SYSTEM_PROMPT)


# ===========================================================================
# C. Safety regression — RBAC, confirmation, Kill Switch unaffected.
# ===========================================================================
class TestSafetyUnaffectedByConsistencyGuidance(unittest.TestCase):
    def test_rbac_unchanged_for_every_tool_this_phase_touches(self):
        self.assertTrue(llm_tools.is_tool_allowed("get_inventory_intelligence", "md"))
        self.assertTrue(llm_tools.is_tool_allowed("get_inventory_intelligence", "desk4"))
        self.assertFalse(llm_tools.is_tool_allowed("get_inventory_intelligence", "desk1"))
        self.assertTrue(llm_tools.is_tool_allowed("get_customer_360", "md"))
        self.assertFalse(llm_tools.is_tool_allowed("get_customer_360", "desk4"))

    def test_control_automation_confirmation_flow_is_unaffected(self):
        from agent_core.communication.send_confirmation import reset_send_confirmation_store_for_tests

        self.addCleanup(reset_send_confirmation_store_for_tests)
        reset_send_confirmation_store_for_tests()
        propose = llm_tools.tool_control_automation({"action": "disable", "job_key": "snapshot"}, "md", "priya")
        self.assertEqual(propose["status"], "CONFIRMATION_REQUIRED")

    def test_kill_switch_still_blocks_run_now(self):
        import tempfile

        from agent_core.communication.send_confirmation import reset_send_confirmation_store_for_tests
        from agent_core.operations.kill_switch import AutomationKillSwitch

        self.addCleanup(reset_send_confirmation_store_for_tests)
        reset_send_confirmation_store_for_tests()

        with tempfile.TemporaryDirectory() as tmp:
            switch = AutomationKillSwitch(state_dir=tmp)
            switch.activate("priya", "md", reason="test")
            with patch("agent_core.operations.kill_switch.get_kill_switch", return_value=switch):
                propose = llm_tools.tool_control_automation({"action": "run_now", "job_key": "snapshot"}, "md", "priya")
                token = propose["confirmation_token"]
                result = llm_tools.tool_control_automation({"action": "run_now", "job_key": "snapshot", "confirmation_token": token}, "md", "priya")
        self.assertEqual(result["status"], "BLOCKED_BY_KILL_SWITCH")

    def test_the_stock_reconciliation_module_itself_never_writes_anything(self):
        import inspect

        from agent_core.stock_intelligence.stock_reconciliation import build_stock_reconciliation

        source = inspect.getsource(build_stock_reconciliation)
        for forbidden in ("open(", ".save(", "write_text(", "to_excel(", "to_sql("):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, source)

    def test_the_reported_actual_current_stock_is_always_the_real_unmodified_input_value(self):
        from agent_core.stock_intelligence.stock_reconciliation import build_stock_reconciliation

        table = [{"product": "A", "current_stock": 123.45, "opening_stock": 0.0, "verified_dispatched_qty": 0.0}]
        result = build_stock_reconciliation(table)
        # expected_stock (0.0) differs from current_stock (123.45) -> a
        # real discrepancy, yet the input's own real current_stock value
        # must still be reported byte-for-byte, never adjusted toward
        # "expected" or rounded away.
        self.assertEqual(result["discrepancies"][0]["actual_current_stock"], 123.45)


if __name__ == "__main__":
    unittest.main()
