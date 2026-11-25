"""Phase 75 — Expand JARVIS UI Navigation Actions.

Four new, flat (parameterless) READ_ONLY navigation action types —
OPEN_OUTSTANDING, OPEN_SALES, OPEN_STOCK, OPEN_AUTOMATION_CENTER — added
through the EXISTING Phase 72 Action Registry (agent_core/llm/actions.py),
with the corresponding ui_action wired into the 4 existing tools whose
results they describe (tool_get_outstanding_intelligence,
tool_get_sales_intelligence, tool_get_inventory_intelligence,
tool_get_automation_status — agent_core/llm/tools.py). No new WRITE
action, no new validation mechanism, no Tally change, no real file I/O:
every test here uses isolated fixtures/mocks, mirroring
tests/test_phase64_automation_center.py's own isolation fixture and
tests/test_phase71_quotation_invoice_tools.py's own mocking convention.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent_core.llm import tools as llm_tools  # noqa: E402
from agent_core.llm.actions import (  # noqa: E402
    ACTION_PARAM_SCHEMA,
    build_ui_action,
    is_valid_ui_action,
)

NEW_ACTION_TYPES = ("OPEN_OUTSTANDING", "OPEN_SALES", "OPEN_STOCK", "OPEN_AUTOMATION_CENTER")


# ---------------------------------------------------------------------------
# A. Action Registry — the 4 new types themselves
# ---------------------------------------------------------------------------
class TestNewActionTypesRegistered(unittest.TestCase):
    def test_all_four_exist_in_the_schema_with_no_required_parameters(self):
        for action_type in NEW_ACTION_TYPES:
            with self.subTest(action_type=action_type):
                self.assertIn(action_type, ACTION_PARAM_SCHEMA)
                self.assertEqual(ACTION_PARAM_SCHEMA[action_type], frozenset())

    def test_all_four_are_read_only(self):
        from agent_core.llm.actions import ACTION_RISK_LEVELS

        for action_type in NEW_ACTION_TYPES:
            self.assertEqual(ACTION_RISK_LEVELS[action_type], "READ_ONLY")

    def test_build_ui_action_succeeds_with_empty_parameters(self):
        for action_type in NEW_ACTION_TYPES:
            with self.subTest(action_type=action_type):
                action = build_ui_action(action_type, {})
                self.assertEqual(action, {"type": action_type, "parameters": {}, "risk_level": "READ_ONLY"})

    def test_build_ui_action_rejects_any_unexpected_parameter(self):
        # These actions take NO parameters — a bug that accidentally
        # attaches one (e.g. a stray customer_name) must be rejected, not
        # silently passed through.
        for action_type in NEW_ACTION_TYPES:
            with self.subTest(action_type=action_type):
                self.assertIsNone(build_ui_action(action_type, {"unexpected": "value"}))

    def test_is_valid_ui_action_accepts_the_well_formed_candidate(self):
        for action_type in NEW_ACTION_TYPES:
            with self.subTest(action_type=action_type):
                self.assertTrue(is_valid_ui_action({"type": action_type, "parameters": {}, "risk_level": "READ_ONLY"}))

    def test_is_valid_ui_action_rejects_a_claimed_write_risk_level(self):
        for action_type in NEW_ACTION_TYPES:
            with self.subTest(action_type=action_type):
                self.assertFalse(is_valid_ui_action({"type": action_type, "parameters": {}, "risk_level": "WRITE"}))

    def test_is_valid_ui_action_rejects_extra_parameters_even_if_risk_level_is_correct(self):
        for action_type in NEW_ACTION_TYPES:
            with self.subTest(action_type=action_type):
                self.assertFalse(is_valid_ui_action({"type": action_type, "parameters": {"extra": 1}, "risk_level": "READ_ONLY"}))

    def test_unknown_action_type_still_rejected(self):
        # Regression guard, mirrors test_phase71's own
        # "arbitrary_tool_name_still_rejected" pattern: adding 4 new
        # entries must never accidentally widen the allowlist to anything
        # not explicitly listed.
        self.assertIsNone(build_ui_action("OPEN_EVERYTHING", {}))
        self.assertFalse(is_valid_ui_action({"type": "OPEN_EVERYTHING", "parameters": {}, "risk_level": "READ_ONLY"}))


# ---------------------------------------------------------------------------
# B. RBAC preservation — adding ui_action to 4 tools' RETURN VALUE must not
# change which roles may call them at all (that gate is TOOL_ROLE_
# REQUIREMENTS / is_tool_allowed(), untouched by this phase).
# ---------------------------------------------------------------------------
class TestRbacUnchangedForTheFourModifiedTools(unittest.TestCase):
    def test_outstanding_still_md_desk3_only(self):
        for role in ("md", "desk3"):
            self.assertTrue(llm_tools.is_tool_allowed("get_outstanding_intelligence", role), role)
        for role in ("desk1", "desk2", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_outstanding_intelligence", role), role)

    def test_sales_still_md_desk1_only(self):
        for role in ("md", "desk1"):
            self.assertTrue(llm_tools.is_tool_allowed("get_sales_intelligence", role), role)
        for role in ("desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_sales_intelligence", role), role)

    def test_stock_still_md_desk4_only(self):
        for role in ("md", "desk4"):
            self.assertTrue(llm_tools.is_tool_allowed("get_inventory_intelligence", role), role)
        for role in ("desk1", "desk2", "desk3"):
            self.assertFalse(llm_tools.is_tool_allowed("get_inventory_intelligence", role), role)

    def test_automation_status_still_md_only(self):
        self.assertTrue(llm_tools.is_tool_allowed("get_automation_status", "md"))
        for role in ("desk1", "desk2", "desk3", "desk4"):
            self.assertFalse(llm_tools.is_tool_allowed("get_automation_status", role), role)

    def test_the_four_new_action_types_require_no_separate_role_gate(self):
        # Action types themselves are not role-gated (same as the
        # existing 6) — the TOOL that attaches them already is; this just
        # confirms no new, parallel permission concept was invented.
        from agent_core.llm import actions as llm_actions

        self.assertFalse(hasattr(llm_actions, "ACTION_ROLE_REQUIREMENTS"))


# ---------------------------------------------------------------------------
# C. Each tool actually attaches the correct ui_action, isolated/mocked —
# no real business-data file is read by any test below.
# ---------------------------------------------------------------------------
class TestToolsAttachTheCorrectUiAction(unittest.TestCase):
    def test_outstanding_business_wide_call_attaches_open_outstanding(self):
        fake_result = {"status": "OBSERVED", "customers": [], "number_of_customers_with_outstanding": 0, "daily_status": "ok", "alerts": []}
        with patch("agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence", return_value=fake_result):
            result = llm_tools.tool_get_outstanding_intelligence({}, "md")
        self.assertEqual(result["ui_action"], {"type": "OPEN_OUTSTANDING", "parameters": {}, "risk_level": "READ_ONLY"})

    def test_outstanding_customer_specific_call_also_attaches_open_outstanding(self):
        fake_result = {"status": "OBSERVED", "customers": [{"client": "ABC Engineers", "total_outstanding": 1000}]}
        fake_identity = {"resolved": True, "canonical_customer_id": "cid_abc", "display_name": "ABC Engineers", "match_names": {"abc engineers"}}
        with patch("agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence", return_value=fake_result), \
             patch("agent_core.llm.tools._resolve_customer_identity", return_value=fake_identity):
            result = llm_tools.tool_get_outstanding_intelligence({"customer_name": "ABC Engineers"}, "md")
        self.assertEqual(result["ui_action"]["type"], "OPEN_OUTSTANDING")

    def test_outstanding_unauthorized_never_attaches_a_ui_action(self):
        from agent_core.outstanding_intelligence.outstanding_intelligence_service import UnauthorizedOutstandingIntelligenceError

        with patch("agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence", side_effect=UnauthorizedOutstandingIntelligenceError("nope")):
            result = llm_tools.tool_get_outstanding_intelligence({}, "desk1")
        self.assertNotIn("ui_action", result)

    def test_sales_attaches_open_sales(self):
        fake = {"status": "OBSERVED", "summary": "ok", "findings": [], "recommendations": [], "data": {}}
        with patch("agent_core.llm.tools._dispatch_agent", return_value=fake):
            result = llm_tools.tool_get_sales_intelligence({}, "md")
        self.assertEqual(result["ui_action"], {"type": "OPEN_SALES", "parameters": {}, "risk_level": "READ_ONLY"})

    def test_sales_unauthorized_never_attaches_a_ui_action(self):
        with patch("agent_core.llm.tools._dispatch_agent", return_value={"status": "UNAUTHORIZED", "reason": "nope"}):
            result = llm_tools.tool_get_sales_intelligence({}, "desk3")
        self.assertNotIn("ui_action", result)

    def test_stock_business_wide_call_attaches_open_stock(self):
        fake_result = {"status": "OBSERVED", "products": [], "health_summary": {}, "alerts": [], "reorder_recommendations": []}
        with patch("agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence", return_value=fake_result):
            result = llm_tools.tool_get_inventory_intelligence({}, "md")
        self.assertEqual(result["ui_action"], {"type": "OPEN_STOCK", "parameters": {}, "risk_level": "READ_ONLY"})

    def test_stock_product_specific_call_also_attaches_open_stock(self):
        fake_result = {"status": "OBSERVED", "products": [{"product": "Omega Paste"}]}
        with patch("agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence", return_value=fake_result):
            result = llm_tools.tool_get_inventory_intelligence({"product_name": "Omega"}, "md")
        self.assertEqual(result["ui_action"]["type"], "OPEN_STOCK")

    def test_stock_unauthorized_never_attaches_a_ui_action(self):
        from agent_core.stock_intelligence.stock_intelligence_service import UnauthorizedStockIntelligenceError

        with patch("agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence", side_effect=UnauthorizedStockIntelligenceError("nope")):
            result = llm_tools.tool_get_inventory_intelligence({}, "desk1")
        self.assertNotIn("ui_action", result)

    def test_automation_status_attaches_open_automation_center(self):
        import tempfile

        from agent_core.operations.automation_config import AutomationConfigStore
        from agent_core.operations.kill_switch import AutomationKillSwitch

        with tempfile.TemporaryDirectory() as tmp:
            cfg_store = AutomationConfigStore(store_dir=Path(tmp) / "cfg")
            kill_switch = AutomationKillSwitch(state_dir=Path(tmp) / "ks")
            with patch("agent_core.operations.automation_config.get_automation_config_store", return_value=cfg_store), \
                 patch("agent_core.operations.kill_switch.get_kill_switch", return_value=kill_switch):
                result = llm_tools.tool_get_automation_status({}, "md")
        self.assertEqual(result["ui_action"], {"type": "OPEN_AUTOMATION_CENTER", "parameters": {}, "risk_level": "READ_ONLY"})


# ---------------------------------------------------------------------------
# D. Client-level re-validation (agent_core/llm/client.py's run_chat()
# gate) — a malformed ui_action from a tool must still be silently
# dropped, exactly as it already was for the original 6 types.
# ---------------------------------------------------------------------------
class TestClientLevelRevalidation(unittest.TestCase):
    def test_is_valid_ui_action_is_the_exact_function_run_chat_uses(self):
        import inspect

        import agent_core.llm.client as client_module

        source = inspect.getsource(client_module)
        self.assertIn("is_valid_ui_action(candidate)", source)

    def test_a_hand_tampered_open_outstanding_with_an_injected_parameter_is_dropped(self):
        tampered = {"type": "OPEN_OUTSTANDING", "parameters": {"redirect_url": "https://evil.example"}, "risk_level": "READ_ONLY"}
        self.assertFalse(is_valid_ui_action(tampered))


if __name__ == "__main__":
    unittest.main()
