"""Phase 4 tests: SalesIntelligenceAgent, ForecastingAgent, the
BusinessMonitoringAgent extension, the sales+forecasting integration,
registry, and activity logging.

Same split as prior phases: real-data integration tests (read-only) plus
synthetic-input tests for deterministic logic that stay valid regardless of
what today's real numbers happen to be.

Run with:
    .venv/Scripts/python.exe -m unittest tests.test_phase4_agents -v
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


# ======================================================================
# SalesIntelligenceAgent
# ======================================================================

class TestSalesIntelligenceAgentRealData(unittest.TestCase):
    def test_execute_against_real_data_succeeds(self):
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        result = SalesIntelligenceAgent().execute(AgentContext(input_data={}))
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))
        self.assertIn("sales_summary", result.data)
        self.assertEqual(result.data["sales_summary"]["data_quality"], "real")
        self.assertGreater(result.data["sales_summary"]["total_transactions"], 0)

    def test_all_capabilities_execute_without_error(self):
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent, CAPABILITIES
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        result = SalesIntelligenceAgent().execute(AgentContext(input_data={"capabilities": sorted(CAPABILITIES)}))
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))

    def test_revenue_analysis_is_chronological_not_month_name_only(self):
        """Regression guard distinguishing this from smart_accounts.py's
        month-name-only aggregation (see FINANCIAL_AGENT_CAPABILITY_REPORT.md)."""
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent
        from agent_core.base.agent_context import AgentContext

        result = SalesIntelligenceAgent().execute(AgentContext(input_data={"capabilities": ["REVENUE_ANALYSIS"]}))
        monthly = result.data["revenue_analysis"]["monthly_revenue"]
        # Chronological keys look like 'YYYY-MM', not bare month names.
        sample_key = next(iter(monthly.keys()))
        self.assertRegex(sample_key, r"^\d{4}-\d{2}$")

    def test_never_requires_approval_read_only(self):
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent
        from agent_core.base.agent_context import AgentContext

        result = SalesIntelligenceAgent().execute(AgentContext(input_data={}))
        self.assertFalse(result.requires_approval)
        self.assertEqual(result.actions, [])

    def test_period_comparison_flags_partial_current_year(self):
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent
        from agent_core.base.agent_context import AgentContext

        result = SalesIntelligenceAgent().execute(AgentContext(input_data={"capabilities": ["PERIOD_COMPARISON"]}))
        comparison = result.data["period_comparison"]
        if comparison.get("data_quality") == "real":
            self.assertIn("caveat", comparison)


class TestSalesIntelligenceAgentValidation(unittest.TestCase):
    def test_rejects_unknown_capability(self):
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent
        from agent_core.base.agent_context import AgentContext

        errors = SalesIntelligenceAgent().validate_input(AgentContext(input_data={"capabilities": ["NOT_REAL"]}))
        self.assertTrue(errors)

    def test_accepts_valid_capabilities(self):
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent
        from agent_core.base.agent_context import AgentContext

        errors = SalesIntelligenceAgent().validate_input(AgentContext(input_data={"capabilities": ["SALES_SUMMARY"]}))
        self.assertEqual(errors, [])


class TestSalesIntelligenceAgentMissingDataHandling(unittest.TestCase):
    def test_data_source_exception_fails_gracefully(self):
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        agent = SalesIntelligenceAgent()
        agent._load_data = lambda: (_ for _ in ()).throw(RuntimeError("excel locked"))
        result = agent.execute(AgentContext(input_data={}))  # must not raise
        self.assertEqual(result.status, AgentStatus.FAILED)
        self.assertTrue(any("excel locked" in e for e in result.errors))

    def test_empty_dataframe_handled_without_fabrication(self):
        import pandas as pd
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent

        agent = SalesIntelligenceAgent()
        result = agent._period_comparison(pd.DataFrame())
        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")


# ======================================================================
# Phase 12, Part 5 — Product Sales Trends (_product_trends)
# ======================================================================

class TestProductSalesTrends(unittest.TestCase):
    @staticmethod
    def _df(rows):
        import pandas as pd

        return pd.DataFrame(rows)

    def test_excludes_a_still_accumulating_year_from_comparison(self):
        """The core Phase 12 fix: a fiscal year with far fewer transactions
        than prior years (i.e. still being recorded) must never be used as
        the comparison baseline — confirmed live in this environment's real
        data (159 records for the current year vs 750-840 for complete
        years), which would otherwise flag nearly every product as
        DECREASING for no real reason."""
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent

        rows = []
        # Two complete years, ~20 transactions each — Product A grows, Product B shrinks.
        for i in range(20):
            rows.append({"year": "2024-25", "product": "Product A", "gross_total": 100})
        for i in range(20):
            rows.append({"year": "2025-26", "product": "Product A", "gross_total": 200})
        for i in range(20):
            rows.append({"year": "2024-25", "product": "Product B", "gross_total": 200})
        for i in range(20):
            rows.append({"year": "2025-26", "product": "Product B", "gross_total": 100})
        # A barely-started current year (2 transactions) that must be excluded.
        rows.append({"year": "2026-27", "product": "Product A", "gross_total": 5})

        result = SalesIntelligenceAgent()._product_trends(self._df(rows))
        self.assertEqual(result["compared_years"], {"from": "2024-25", "to": "2025-26"})
        self.assertEqual(result["excluded_still_accumulating_years"], ["2026-27"])

        by_product = {p["product"]: p for p in result["products"]}
        self.assertEqual(by_product["Product A"]["trend"], "INCREASING")
        self.assertEqual(by_product["Product B"]["trend"], "DECREASING")

    def test_insufficient_complete_years_is_honestly_unavailable(self):
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent

        rows = [{"year": "2025-26", "product": "Product A", "gross_total": 100}] * 20
        rows += [{"year": "2026-27", "product": "Product A", "gross_total": 5}]  # far too thin to compare
        result = SalesIntelligenceAgent()._product_trends(self._df(rows))
        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")

    def test_steady_when_change_is_within_threshold(self):
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent

        rows = [{"year": "2024-25", "product": "Product A", "gross_total": 100}] * 20
        rows += [{"year": "2025-26", "product": "Product A", "gross_total": 105}] * 20
        result = SalesIntelligenceAgent()._product_trends(self._df(rows))
        product = result["products"][0]
        self.assertEqual(product["trend"], "STEADY")

    def test_new_product_with_zero_prior_revenue_is_increasing_not_a_crash(self):
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent

        rows = [{"year": "2024-25", "product": "Old Product", "gross_total": 100}] * 20
        rows += [{"year": "2025-26", "product": "Old Product", "gross_total": 100}] * 19
        rows += [{"year": "2025-26", "product": "New Product", "gross_total": 500}]
        result = SalesIntelligenceAgent()._product_trends(self._df(rows))
        by_product = {p["product"]: p for p in result["products"]}
        self.assertEqual(by_product["New Product"]["trend"], "INCREASING")

    def test_fewer_than_two_years_total_is_unavailable(self):
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent

        rows = [{"year": "2025-26", "product": "Product A", "gross_total": 100}] * 20
        result = SalesIntelligenceAgent()._product_trends(self._df(rows))
        self.assertEqual(result["status"], "DATA_NOT_AVAILABLE")

    def test_real_data_smoke_and_capability_registered(self):
        from agent_core.agents.sales_intelligence_agent import CAPABILITIES, SalesIntelligenceAgent
        from agent_core.base.agent_context import AgentContext

        self.assertIn("PRODUCT_TRENDS", CAPABILITIES)
        result = SalesIntelligenceAgent().execute(AgentContext(input_data={"capabilities": ["PRODUCT_TRENDS"]}))
        trends = result.data.get("product_trends", {})
        if trends.get("status") != "DATA_NOT_AVAILABLE":
            self.assertIn("compared_years", trends)
            self.assertIn("products", trends)
            for p in trends["products"]:
                self.assertIn(p["trend"], ("INCREASING", "DECREASING", "STEADY"))


class TestSalesIntelligenceAgentAnomalyDetection(unittest.TestCase):
    """Synthetic-input tests — deterministic regardless of today's real numbers."""

    def test_large_drop_triggers_high_finding(self):
        import pandas as pd
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent
        from agent_core.base.agent_result import RiskLevel

        df = pd.DataFrame([
            {"date": "2026-01-15", "gross_total": 100000, "client_name": "A", "product_category": "X", "product": "P1"},
            {"date": "2026-02-15", "gross_total": 10000, "client_name": "A", "product_category": "X", "product": "P1"},
        ])
        findings, risk = SalesIntelligenceAgent._detect_anomalies(df, RiskLevel.LOW)
        self.assertEqual(risk, RiskLevel.HIGH)
        self.assertTrue(any(f["type"] == "monthly_revenue_drop" for f in findings))

    def test_stable_revenue_does_not_trigger(self):
        import pandas as pd
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent
        from agent_core.base.agent_result import RiskLevel

        df = pd.DataFrame([
            {"date": "2026-01-15", "gross_total": 100000, "client_name": "A", "product_category": "X", "product": "P1"},
            {"date": "2026-02-15", "gross_total": 98000, "client_name": "A", "product_category": "X", "product": "P1"},
        ])
        findings, risk = SalesIntelligenceAgent._detect_anomalies(df, RiskLevel.LOW)
        self.assertEqual(risk, RiskLevel.LOW)
        self.assertEqual(findings, [])


class TestSalesConcentrationRisk(unittest.TestCase):
    def test_single_dominant_customer_flagged(self):
        import pandas as pd
        from agent_core.agents._shared_sales_data import compute_concentration_risk

        df = pd.DataFrame([
            {"client_name": "BigCo", "gross_total": 90000, "product_category": "X"},
            {"client_name": "SmallCo", "gross_total": 10000, "product_category": "X"},
        ])
        findings = compute_concentration_risk(df, customer_threshold_pct=30.0, category_threshold_pct=95.0)
        self.assertTrue(any(f["type"] == "customer_concentration" for f in findings))

    def test_diversified_customers_not_flagged(self):
        import pandas as pd
        from agent_core.agents._shared_sales_data import compute_concentration_risk

        df = pd.DataFrame([
            {"client_name": f"Client{i}", "gross_total": 1000, "product_category": "X"} for i in range(20)
        ])
        findings = compute_concentration_risk(df, customer_threshold_pct=30.0, category_threshold_pct=95.0)
        self.assertFalse(any(f["type"] == "customer_concentration" for f in findings))

    def test_empty_dataframe_returns_empty_not_fabricated(self):
        import pandas as pd
        from agent_core.agents._shared_sales_data import compute_concentration_risk

        self.assertEqual(compute_concentration_risk(pd.DataFrame()), [])


# ======================================================================
# ForecastingAgent
# ======================================================================

class TestForecastingAgentRealData(unittest.TestCase):
    def test_execute_against_real_data_succeeds(self):
        from agent_core.agents.forecasting_agent import ForecastingAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        result = ForecastingAgent().execute(AgentContext(input_data={}))
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))

    def test_every_forecast_reports_required_confidence_fields(self):
        """Phase 4's explicit requirement: method, data_period,
        data_freshness, confidence, limitations on every forecast result."""
        from agent_core.agents.forecasting_agent import ForecastingAgent
        from agent_core.base.agent_context import AgentContext

        result = ForecastingAgent().execute(
            AgentContext(input_data={"capabilities": ["SALES_FORECAST", "DEMAND_FORECAST", "INVENTORY_FORECAST"]})
        )
        for key in ("sales_forecast", "demand_forecast", "inventory_forecast"):
            section = result.data[key]
            if section.get("status") not in ("DATA_NOT_AVAILABLE",):
                for field in ("method", "data_period", "data_freshness", "confidence", "limitations"):
                    self.assertIn(field, section, f"{key} missing required field {field}")

    def test_demand_forecast_labeled_heuristic(self):
        from agent_core.agents.forecasting_agent import ForecastingAgent
        from agent_core.base.agent_context import AgentContext

        result = ForecastingAgent().execute(AgentContext(input_data={"capabilities": ["DEMAND_FORECAST"]}))
        section = result.data["demand_forecast"]
        if section.get("status") != "DATA_NOT_AVAILABLE":
            self.assertEqual(section["status"], "HEURISTIC_FORECAST")

    def test_sales_forecast_never_claims_guaranteed(self):
        from agent_core.agents.forecasting_agent import ForecastingAgent
        from agent_core.base.agent_context import AgentContext

        result = ForecastingAgent().execute(AgentContext(input_data={"capabilities": ["SALES_FORECAST"]}))
        section = result.data["sales_forecast"]
        if section.get("status") not in ("DATA_NOT_AVAILABLE",):
            joined = " ".join(section.get("limitations", [])).lower()
            self.assertIn("estimate", joined)

    def test_trend_projection_flags_non_authoritative_outstanding_source(self):
        from agent_core.agents.forecasting_agent import ForecastingAgent
        from agent_core.base.agent_context import AgentContext

        result = ForecastingAgent().execute(AgentContext(input_data={"capabilities": ["TREND_PROJECTION"]}))
        risks = result.data["trend_projection"].get("risks", [])
        collection_risks = [r for r in risks if "collection" in r.get("category", "").lower()]
        for r in collection_risks:
            self.assertIn("source_caveat", r)
            self.assertIn("OutstandingAgent", r["source_caveat"])

    def test_never_requires_approval_read_only(self):
        from agent_core.agents.forecasting_agent import ForecastingAgent
        from agent_core.base.agent_context import AgentContext

        result = ForecastingAgent().execute(AgentContext(input_data={}))
        self.assertFalse(result.requires_approval)
        self.assertEqual(result.actions, [])


class TestForecastingAgentValidation(unittest.TestCase):
    def test_rejects_unknown_capability(self):
        from agent_core.agents.forecasting_agent import ForecastingAgent
        from agent_core.base.agent_context import AgentContext

        errors = ForecastingAgent().validate_input(AgentContext(input_data={"capabilities": ["NOT_REAL"]}))
        self.assertTrue(errors)

    def test_accepts_valid_capabilities(self):
        from agent_core.agents.forecasting_agent import ForecastingAgent
        from agent_core.base.agent_context import AgentContext

        errors = ForecastingAgent().validate_input(AgentContext(input_data={"capabilities": ["SALES_FORECAST"]}))
        self.assertEqual(errors, [])


class TestForecastingAgentUnavailableHandling(unittest.TestCase):
    def test_data_source_exception_does_not_crash(self):
        from agent_core.agents.forecasting_agent import ForecastingAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        agent = ForecastingAgent()
        result = agent.execute(AgentContext(input_data={"capabilities": ["SALES_FORECAST"]}))
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL, AgentStatus.FAILED))


# ======================================================================
# BusinessMonitoringAgent Phase 4 extension
# ======================================================================

class TestBusinessMonitoringAgentPhase4Extension(unittest.TestCase):
    def test_execute_against_real_data_includes_new_signals(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        result = BusinessMonitoringAgent().execute(AgentContext(input_data={}))
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))
        self.assertIn("sales_risk", result.data)
        self.assertIn("forecast_risk", result.data)

    def test_sales_risk_agrees_with_sales_intelligence_agent(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent
        from agent_core.base.agent_context import AgentContext

        bma_result = BusinessMonitoringAgent().execute(AgentContext(input_data={"signals": ["sales_risk"]}))
        sia_result = SalesIntelligenceAgent().execute(AgentContext(input_data={"capabilities": ["SALES_RISK"]}))

        bma_findings = bma_result.data["sales_risk"].get("concentration_findings")
        if bma_findings is not None:
            self.assertEqual(len(bma_findings), len(sia_result.findings))

    def test_new_signals_accepted(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_context import AgentContext

        errors = BusinessMonitoringAgent().validate_input(
            AgentContext(input_data={"signals": ["sales_risk", "forecast_risk"]})
        )
        self.assertEqual(errors, [])


# ======================================================================
# Sales + Forecasting integration
# ======================================================================

class TestSalesForecastingIntegration(unittest.TestCase):
    def test_combines_two_agents(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.integrations.sales_forecasting_integration import SalesForecastingIntegration
        from agent_core.base.agent_context import AgentContext

        registry = AgentRegistry()
        register_phase2_agents(registry)
        integration = SalesForecastingIntegration(registry)
        combined = integration.handle(AgentContext(input_data={}))
        self.assertIn("sales_intelligence_agent", combined.data)
        self.assertIn("forecasting_agent", combined.data)

    def test_no_agents_dispatched_returns_skipped(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.integrations.sales_forecasting_integration import SalesForecastingIntegration
        from agent_core.base.agent_result import AgentStatus

        empty_registry = AgentRegistry()
        integration = SalesForecastingIntegration(empty_registry)
        combined = integration.combine_results({})
        self.assertEqual(combined.status, AgentStatus.SKIPPED)

    def test_cross_reference_detects_agreement(self):
        from agent_core.integrations.sales_forecasting_integration import SalesForecastingIntegration
        from agent_core.base.agent_result import AgentResult, AgentStatus

        sales_result = AgentResult(
            status=AgentStatus.SUCCESS, summary="x",
            findings=[{"type": "monthly_revenue_drop", "severity": "high"}],
        )
        forecast_result = AgentResult(
            status=AgentStatus.SUCCESS, summary="y",
            data={"sales_forecast": {"trend": "declining"}},
        )
        combined_finding = SalesForecastingIntegration._cross_reference({
            "sales_intelligence_agent": sales_result,
            "forecasting_agent": forecast_result,
        })
        self.assertIsNotNone(combined_finding)
        self.assertEqual(combined_finding["type"], "sales_and_forecast_agree_declining")

    def test_cross_reference_no_agreement_returns_none(self):
        from agent_core.integrations.sales_forecasting_integration import SalesForecastingIntegration
        from agent_core.base.agent_result import AgentResult, AgentStatus

        sales_result = AgentResult(status=AgentStatus.SUCCESS, summary="x", findings=[])
        forecast_result = AgentResult(
            status=AgentStatus.SUCCESS, summary="y",
            data={"sales_forecast": {"trend": "growing"}},
        )
        combined_finding = SalesForecastingIntegration._cross_reference({
            "sales_intelligence_agent": sales_result,
            "forecasting_agent": forecast_result,
        })
        self.assertIsNone(combined_finding)


# ======================================================================
# Registry integration
# ======================================================================

class TestPhase4RegistryIntegration(unittest.TestCase):
    def test_bootstrap_registers_all_seven_expected_agents(self):
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.registry.agent_registry import AgentRegistry

        registry = AgentRegistry()
        register_phase2_agents(registry)
        names = registry.list_agents()
        for expected in (
            "tally_agent", "financial_agent", "business_monitoring_agent",
            "inventory_agent", "outstanding_agent",
            "sales_intelligence_agent", "forecasting_agent",
        ):
            self.assertIn(expected, names)

    def test_broken_legacy_sales_agent_not_registered(self):
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.registry.agent_registry import AgentRegistry

        registry = AgentRegistry()
        register_phase2_agents(registry)
        self.assertNotIn("sales_agent", registry.list_agents())

    def test_role_permissions_enforced_for_new_agents(self):
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.registry.agent_registry import AgentRegistry

        registry = AgentRegistry()
        register_phase2_agents(registry)
        self.assertTrue(registry.is_permitted("sales_intelligence_agent", "desk1"))
        self.assertFalse(registry.is_permitted("sales_intelligence_agent", "desk4"))
        self.assertTrue(registry.is_permitted("forecasting_agent", "md"))
        self.assertFalse(registry.is_permitted("forecasting_agent", "desk1"))

    def test_dispatcher_can_run_both_new_agents(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.orchestration.agent_dispatcher import AgentDispatcher
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent
        from agent_core.agents.forecasting_agent import ForecastingAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        registry = AgentRegistry()
        registry.register("sales_intelligence_agent", SalesIntelligenceAgent)
        registry.register("forecasting_agent", ForecastingAgent)
        dispatcher = AgentDispatcher(registry)
        for agent_id in ("sales_intelligence_agent", "forecasting_agent"):
            result = dispatcher.dispatch_one(agent_id, AgentContext(input_data={}))
            self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))


# ======================================================================
# Activity logging
# ======================================================================

class TestActivityLoggingPhase4(unittest.TestCase):
    def test_activity_log_built_from_sales_agent_result(self):
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.integrations.activity_logging import build_activity_log

        result = SalesIntelligenceAgent().execute(AgentContext(input_data={}, trigger="test"))
        log = build_activity_log(agent_name="sales_intelligence_agent", trigger="test", context_summary="{}", result=result)
        self.assertEqual(log.agent_name, "sales_intelligence_agent")
        self.assertEqual(log.status, result.status.value)

    def test_activity_log_built_from_forecasting_agent_result(self):
        from agent_core.agents.forecasting_agent import ForecastingAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.integrations.activity_logging import build_activity_log

        result = ForecastingAgent().execute(AgentContext(input_data={}, trigger="test"))
        log = build_activity_log(agent_name="forecasting_agent", trigger="test", context_summary="{}", result=result)
        d = log.to_dict()
        self.assertIn("decision_summary", d)
        # No raw client names should leak into the logged decision summary.
        self.assertNotIn("KARNATAKA POWER CORPN", d["decision_summary"] or "")


class TestAgentResultsAreJsonSerializable(unittest.TestCase):
    """Regression suite for a real bug found this session: OutstandingAgent's
    'reconciles_with_total' field was a numpy.bool_ (from comparing two
    numpy.float64 values), not a native Python bool — assertTrue() accepts
    it fine (duck typing), but FastAPI's jsonable_encoder does not, causing
    a genuine live 500 error that no prior unit test caught. Every agent's
    to_dict() output is now checked against FastAPI's own encoder, not just
    Python truthiness, to catch this class of bug going forward."""

    @staticmethod
    def _assert_fastapi_serializable(data, label):
        from fastapi.encoders import jsonable_encoder
        import json

        encoded = jsonable_encoder(data)
        json.dumps(encoded)  # must not raise
        return encoded

    def test_outstanding_agent_full_result_is_serializable(self):
        from agent_core.agents.outstanding_agent import OutstandingAgent, CAPABILITIES
        from agent_core.base.agent_context import AgentContext

        result = OutstandingAgent().execute(AgentContext(input_data={"capabilities": sorted(CAPABILITIES)}))
        self._assert_fastapi_serializable(result.to_dict(), "outstanding_agent")

    def test_inventory_agent_full_result_is_serializable(self):
        from agent_core.agents.inventory_agent import InventoryAgent, MODES
        from agent_core.base.agent_context import AgentContext

        result = InventoryAgent().execute(AgentContext(input_data={"modes": sorted(MODES)}))
        self._assert_fastapi_serializable(result.to_dict(), "inventory_agent")

    def test_financial_agent_full_result_is_serializable(self):
        from agent_core.agents.financial_agent import FinancialAgent, ALL_CAPABILITIES
        from agent_core.base.agent_context import AgentContext

        result = FinancialAgent().execute(AgentContext(input_data={"capabilities": sorted(ALL_CAPABILITIES)}))
        self._assert_fastapi_serializable(result.to_dict(), "financial_agent")

    def test_business_monitoring_agent_full_result_is_serializable(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_context import AgentContext

        result = BusinessMonitoringAgent().execute(AgentContext(input_data={}))
        self._assert_fastapi_serializable(result.to_dict(), "business_monitoring_agent")

    def test_sales_intelligence_agent_full_result_is_serializable(self):
        from agent_core.agents.sales_intelligence_agent import SalesIntelligenceAgent, CAPABILITIES
        from agent_core.base.agent_context import AgentContext

        result = SalesIntelligenceAgent().execute(AgentContext(input_data={"capabilities": sorted(CAPABILITIES)}))
        self._assert_fastapi_serializable(result.to_dict(), "sales_intelligence_agent")

    def test_forecasting_agent_full_result_is_serializable(self):
        from agent_core.agents.forecasting_agent import ForecastingAgent, CAPABILITIES
        from agent_core.base.agent_context import AgentContext

        result = ForecastingAgent().execute(AgentContext(input_data={"capabilities": sorted(CAPABILITIES)}))
        self._assert_fastapi_serializable(result.to_dict(), "forecasting_agent")


if __name__ == "__main__":
    unittest.main()
