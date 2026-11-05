"""Phase 3 tests: InventoryAgent, OutstandingAgent, the BusinessMonitoringAgent
extension, registry integration, and activity logging.

Same split as Phase 2's test suite: real-data integration tests (read-only)
plus synthetic-input tests for deterministic threshold/risk logic that stay
valid regardless of what today's real numbers happen to be.

Run with:
    .venv/Scripts/python.exe -m unittest tests.test_phase3_agents -v
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


# ======================================================================
# InventoryAgent
# ======================================================================

class TestInventoryAgentRealData(unittest.TestCase):
    def test_execute_against_real_data_succeeds(self):
        from agent_core.agents.inventory_agent import InventoryAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        result = InventoryAgent().execute(AgentContext(input_data={}))
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))
        self.assertIn("summary", result.data)
        self.assertEqual(result.data["summary"]["data_quality"], "real")

    def test_all_modes_execute_without_error(self):
        from agent_core.agents.inventory_agent import InventoryAgent, MODES
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        result = InventoryAgent().execute(AgentContext(input_data={"modes": sorted(MODES)}))
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))
        for mode_key in ("summary", "excess_stock", "stock_value", "movement_analysis",
                          "slow_moving", "fast_moving", "forecast", "reorder_recommendations"):
            self.assertIn(mode_key, result.data)

    def test_stock_value_never_claims_the_excel_source_and_is_labeled(self):
        """Regression guard: the live Excel stock source has NO value field
        (confirmed in INVENTORY_AGENT_CAPABILITY_REPORT.md) — this
        capability must come from a real source (Tally — owner decision
        2026-11-05, preferred when available — or the fallback
        data/permaweld.db SQLite snapshot) and be clearly labeled as
        whichever one actually answered, never silently attributed to
        Excel."""
        from agent_core.agents.inventory_agent import InventoryAgent
        from agent_core.base.agent_context import AgentContext

        result = InventoryAgent().execute(AgentContext(input_data={"modes": ["STOCK_VALUE"]}))
        stock_value = result.data["stock_value"]
        if stock_value.get("data_quality") == "real":
            self.assertNotIn("excel", stock_value["source"].lower())
            if "Tally" in stock_value["source"]:
                self.assertIn("tally_data_as_of", stock_value)
            else:
                self.assertIn("permaweld.db", stock_value["source"])
                self.assertIn("freshness_warning", stock_value)

    def test_forecast_is_labeled_estimated(self):
        from agent_core.agents.inventory_agent import InventoryAgent
        from agent_core.base.agent_context import AgentContext

        result = InventoryAgent().execute(AgentContext(input_data={"modes": ["FORECAST"]}))
        forecast = result.data["forecast"]
        if forecast.get("data_quality"):
            self.assertEqual(forecast["data_quality"], "estimated")
            self.assertIn("caveat", forecast)

    def test_excess_stock_is_labeled_heuristic_not_real(self):
        from agent_core.agents.inventory_agent import InventoryAgent
        from agent_core.base.agent_context import AgentContext

        result = InventoryAgent().execute(AgentContext(input_data={"modes": ["EXCESS_STOCK"]}))
        excess = result.data["excess_stock"]
        if excess.get("data_quality"):
            self.assertEqual(excess["data_quality"], "heuristic")
            self.assertIn("definition", excess)

    def test_never_requires_approval_read_only(self):
        from agent_core.agents.inventory_agent import InventoryAgent
        from agent_core.base.agent_context import AgentContext

        result = InventoryAgent().execute(AgentContext(input_data={}))
        self.assertFalse(result.requires_approval)
        self.assertEqual(result.actions, [])


class TestInventoryAgentValidation(unittest.TestCase):
    def test_rejects_unknown_mode(self):
        from agent_core.agents.inventory_agent import InventoryAgent
        from agent_core.base.agent_context import AgentContext

        errors = InventoryAgent().validate_input(AgentContext(input_data={"modes": ["NOT_A_REAL_MODE"]}))
        self.assertTrue(errors)

    def test_accepts_valid_modes(self):
        from agent_core.agents.inventory_agent import InventoryAgent
        from agent_core.base.agent_context import AgentContext

        errors = InventoryAgent().validate_input(AgentContext(input_data={"modes": ["SUMMARY", "LOW_STOCK"]}))
        self.assertEqual(errors, [])


class TestInventoryAgentMissingDataHandling(unittest.TestCase):
    def test_data_source_exception_degrades_to_partial_not_crash(self):
        from agent_core.agents.inventory_agent import InventoryAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        agent = InventoryAgent()
        agent._load_summary = lambda: (_ for _ in ()).throw(RuntimeError("stock file locked"))
        agent._load_combined_df = lambda: (_ for _ in ()).throw(RuntimeError("stock file locked"))
        result = agent.execute(AgentContext(input_data={}))  # must not raise
        self.assertIn(result.status, (AgentStatus.PARTIAL, AgentStatus.FAILED))

    def test_empty_dataframe_returns_data_not_available_not_fabricated(self):
        import pandas as pd
        from agent_core.agents.inventory_agent import InventoryAgent

        result = InventoryAgent._excess_stock(pd.DataFrame(), {})
        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")


class TestInventoryAgentLowStockDetection(unittest.TestCase):
    """Synthetic-input tests — deterministic regardless of today's real counts."""

    def test_high_out_of_stock_triggers_high_risk(self):
        from agent_core.agents.inventory_agent import InventoryAgent
        from agent_core.base.agent_result import RiskLevel

        findings, risk = InventoryAgent._check_low_stock(
            {"out_of_stock": 20, "low_stock": 5}, [], RiskLevel.LOW
        )
        self.assertEqual(risk, RiskLevel.HIGH)
        self.assertTrue(any(f["type"] == "out_of_stock_high" for f in findings))

    def test_low_counts_do_not_trigger(self):
        from agent_core.agents.inventory_agent import InventoryAgent
        from agent_core.base.agent_result import RiskLevel

        findings, risk = InventoryAgent._check_low_stock(
            {"out_of_stock": 0, "low_stock": 1}, [], RiskLevel.LOW
        )
        self.assertEqual(risk, RiskLevel.LOW)
        self.assertEqual(findings, [])


# ======================================================================
# OutstandingAgent
# ======================================================================

class TestOutstandingAgentRealData(unittest.TestCase):
    def test_execute_against_real_data_succeeds(self):
        from agent_core.agents.outstanding_agent import OutstandingAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        result = OutstandingAgent().execute(AgentContext(input_data={}))
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))
        self.assertIn("total_outstanding", result.data)

    def test_trend_analysis_is_explicitly_not_available(self):
        from agent_core.agents.outstanding_agent import OutstandingAgent
        from agent_core.base.agent_context import AgentContext

        result = OutstandingAgent().execute(AgentContext(input_data={"capabilities": ["TREND_ANALYSIS"]}))
        self.assertEqual(result.data["trend_analysis"]["status"], "DATA_NOT_AVAILABLE")

    def test_never_requires_approval_read_only(self):
        from agent_core.agents.outstanding_agent import OutstandingAgent
        from agent_core.base.agent_context import AgentContext

        result = OutstandingAgent().execute(AgentContext(input_data={}))
        self.assertFalse(result.requires_approval)
        self.assertEqual(result.actions, [])

    def test_uses_smart_accounts_directly_no_parallel_calculation(self):
        """Regression guard: the agent's total must always exactly equal
        smart_accounts.calculate_outstanding_analysis()'s own total — proving
        no second, parallel calculation exists."""
        from agent_core.agents.outstanding_agent import OutstandingAgent
        from agent_core.base.agent_context import AgentContext
        from smart_accounts import calculate_outstanding_analysis

        authoritative = calculate_outstanding_analysis()["total_outstanding"]
        result = OutstandingAgent().execute(AgentContext(input_data={"capabilities": ["TOTAL_OUTSTANDING"]}))
        agent_total = result.data["total_outstanding"]["total_outstanding"]
        self.assertAlmostEqual(authoritative, agent_total, delta=0.01)


class TestOutstandingAgentValidation(unittest.TestCase):
    def test_rejects_unknown_capability(self):
        from agent_core.agents.outstanding_agent import OutstandingAgent
        from agent_core.base.agent_context import AgentContext

        errors = OutstandingAgent().validate_input(AgentContext(input_data={"capabilities": ["NOT_REAL"]}))
        self.assertTrue(errors)

    def test_accepts_valid_capabilities(self):
        from agent_core.agents.outstanding_agent import OutstandingAgent
        from agent_core.base.agent_context import AgentContext

        errors = OutstandingAgent().validate_input(AgentContext(input_data={"capabilities": ["TOTAL_OUTSTANDING", "AGING_ANALYSIS"]}))
        self.assertEqual(errors, [])


class TestOutstandingAgentRiskClassification(unittest.TestCase):
    """Synthetic-input tests for the deterministic risk rule."""

    def test_critical_bucket_yields_critical_risk(self):
        import pandas as pd
        from agent_core.agents._shared_outstanding_risk import classify_client_risk

        df = pd.DataFrame([
            {"client_name": "Acme", "pending_amount": 10000, "days_0_30": 0,
             "days_30_60": 0, "days_60_90": 0, "days_90_180": 0, "days_180_360": 10000},
        ])
        result = classify_client_risk(df)
        self.assertEqual(result[0]["risk"], "CRITICAL")

    def test_only_0_30_bucket_yields_low_risk(self):
        import pandas as pd
        from agent_core.agents._shared_outstanding_risk import classify_client_risk

        df = pd.DataFrame([
            {"client_name": "Beta Co", "pending_amount": 5000, "days_0_30": 5000,
             "days_30_60": 0, "days_60_90": 0, "days_90_180": 0, "days_180_360": 0},
        ])
        result = classify_client_risk(df)
        self.assertEqual(result[0]["risk"], "LOW")

    def test_large_amount_escalates_to_critical_even_in_low_bucket(self):
        import pandas as pd
        from agent_core.agents._shared_outstanding_risk import classify_client_risk
        from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS

        big_amount = DEFAULT_THRESHOLDS.OUTSTANDING_AGING_CRITICAL_AMOUNT + 1
        df = pd.DataFrame([
            {"client_name": "Big Spender", "pending_amount": big_amount, "days_0_30": big_amount,
             "days_30_60": 0, "days_60_90": 0, "days_90_180": 0, "days_180_360": 0},
        ])
        result = classify_client_risk(df)
        self.assertEqual(result[0]["risk"], "CRITICAL")

    def test_empty_dataframe_returns_empty_list_not_fabricated(self):
        import pandas as pd
        from agent_core.agents._shared_outstanding_risk import classify_client_risk

        self.assertEqual(classify_client_risk(pd.DataFrame()), [])

    def test_results_sorted_by_severity_then_amount(self):
        import pandas as pd
        from agent_core.agents._shared_outstanding_risk import classify_client_risk

        df = pd.DataFrame([
            {"client_name": "Low1", "pending_amount": 100, "days_0_30": 100,
             "days_30_60": 0, "days_60_90": 0, "days_90_180": 0, "days_180_360": 0},
            {"client_name": "Critical1", "pending_amount": 200, "days_0_30": 0,
             "days_30_60": 0, "days_60_90": 0, "days_90_180": 0, "days_180_360": 200},
        ])
        result = classify_client_risk(df)
        self.assertEqual(result[0]["client"], "Critical1")


# ======================================================================
# BusinessMonitoringAgent extension (Phase 3 Part 7)
# ======================================================================

class TestBusinessMonitoringAgentPhase3Extension(unittest.TestCase):
    def test_execute_against_real_data_includes_new_signals(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        result = BusinessMonitoringAgent().execute(AgentContext(input_data={}))
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))
        self.assertIn("inventory_risk", result.data)
        self.assertIn("outstanding_risk", result.data)

    def test_outstanding_risk_agrees_with_outstanding_agent(self):
        """Regression guard: both must use the exact same shared rule."""
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.agents.outstanding_agent import OutstandingAgent
        from agent_core.base.agent_context import AgentContext

        bma_result = BusinessMonitoringAgent().execute(AgentContext(input_data={"signals": ["outstanding_risk"]}))
        oa_result = OutstandingAgent().execute(AgentContext(input_data={"capabilities": ["RISK_ANALYSIS"]}))

        bma_counts = bma_result.data["outstanding_risk"].get("counts_by_risk")
        oa_counts = oa_result.data["risk_analysis"].get("counts_by_risk")
        if bma_counts and oa_counts:
            self.assertEqual(bma_counts, oa_counts)

    def test_disabled_signal_rejected(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_context import AgentContext

        errors = BusinessMonitoringAgent().validate_input(AgentContext(input_data={"signals": ["profit"]}))
        self.assertTrue(errors)

    def test_new_signals_accepted(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_context import AgentContext

        errors = BusinessMonitoringAgent().validate_input(
            AgentContext(input_data={"signals": ["inventory_risk", "outstanding_risk"]})
        )
        self.assertEqual(errors, [])


# ======================================================================
# Registry integration
# ======================================================================

class TestPhase3RegistryIntegration(unittest.TestCase):
    def test_bootstrap_registers_all_five_expected_agents(self):
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.registry.agent_registry import AgentRegistry

        registry = AgentRegistry()
        register_phase2_agents(registry)
        names = registry.list_agents()
        for expected in ("tally_agent", "financial_agent", "business_monitoring_agent",
                          "inventory_agent", "outstanding_agent"):
            self.assertIn(expected, names)

    def test_broken_legacy_agents_still_not_registered(self):
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.registry.agent_registry import AgentRegistry

        registry = AgentRegistry()
        register_phase2_agents(registry)
        names = registry.list_agents()
        self.assertNotIn("sales_agent", names)
        self.assertNotIn("tender_agent", names)
        self.assertNotIn("data_analysis_agent", names)

    def test_dispatcher_can_run_inventory_agent(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.orchestration.agent_dispatcher import AgentDispatcher
        from agent_core.agents.inventory_agent import InventoryAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        registry = AgentRegistry()
        registry.register("inventory_agent", InventoryAgent)
        result = AgentDispatcher(registry).dispatch_one("inventory_agent", AgentContext(input_data={}))
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))

    def test_dispatcher_can_run_outstanding_agent(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.orchestration.agent_dispatcher import AgentDispatcher
        from agent_core.agents.outstanding_agent import OutstandingAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        registry = AgentRegistry()
        registry.register("outstanding_agent", OutstandingAgent)
        result = AgentDispatcher(registry).dispatch_one("outstanding_agent", AgentContext(input_data={}))
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))

    def test_role_permissions_enforced_for_new_agents(self):
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.registry.agent_registry import AgentRegistry

        registry = AgentRegistry()
        register_phase2_agents(registry)
        self.assertTrue(registry.is_permitted("inventory_agent", "desk4"))
        self.assertFalse(registry.is_permitted("inventory_agent", "desk1"))
        self.assertTrue(registry.is_permitted("outstanding_agent", "desk3"))
        self.assertFalse(registry.is_permitted("outstanding_agent", "desk1"))


# ======================================================================
# Activity logging
# ======================================================================

class TestActivityLoggingPhase3(unittest.TestCase):
    def test_activity_log_built_from_inventory_agent_result(self):
        from agent_core.agents.inventory_agent import InventoryAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.integrations.activity_logging import build_activity_log

        result = InventoryAgent().execute(AgentContext(input_data={}, trigger="test"))
        log = build_activity_log(agent_name="inventory_agent", trigger="test", context_summary="{}", result=result)
        self.assertEqual(log.agent_name, "inventory_agent")
        self.assertEqual(log.status, result.status.value)

    def test_activity_log_built_from_outstanding_agent_result(self):
        from agent_core.agents.outstanding_agent import OutstandingAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.integrations.activity_logging import build_activity_log

        result = OutstandingAgent().execute(AgentContext(input_data={}, trigger="test"))
        log = build_activity_log(agent_name="outstanding_agent", trigger="test", context_summary="{}", result=result)
        self.assertEqual(log.agent_name, "outstanding_agent")
        d = log.to_dict()
        self.assertIn("decision_summary", d)
        # decision_summary should be built from findings/summary, not raw
        # business data dumps (see Part 9's "do not log unnecessary
        # sensitive raw business data").
        self.assertNotIn("KARNATAKA POWER CORPN", d["decision_summary"] or "")


if __name__ == "__main__":
    unittest.main()
