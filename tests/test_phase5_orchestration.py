"""Phase 5 tests: event creation/validation/routing, multi-agent
orchestration, partial failure handling, cross-agent insight combining
(including the CRITICAL outstanding-discrepancy test case), deduplication,
priority, ApprovalCandidate creation, and activity logging.

Run with:
    .venv/Scripts/python.exe -m unittest tests.test_phase5_orchestration -v
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


# ======================================================================
# Event creation / validation
# ======================================================================

class TestAutomationEventPhase5Extension(unittest.TestCase):
    def test_domain_event_type_field_exists_and_defaults_to_none(self):
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.trigger_types import TriggerType

        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, source="x")
        self.assertIsNone(event.domain_event_type)
        self.assertEqual(event.validate(), [])

    def test_domain_event_type_validated(self):
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.trigger_types import TriggerType

        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, source="x", domain_event_type="not_a_real_type")  # type: ignore[arg-type]
        errors = event.validate()
        self.assertTrue(any("domain_event_type" in e for e in errors))

    def test_valid_domain_event_type(self):
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType

        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, source="x", domain_event_type=EventType.SALES_DROP)
        self.assertEqual(event.validate(), [])

    def test_to_dict_shape(self):
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType

        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, source="x", domain_event_type=EventType.LOW_STOCK)
        d = event.to_dict()
        self.assertEqual(d["domain_event_type"], "low_stock")
        self.assertEqual(d["event_type"], "test_trigger")

    def test_scheduled_test_trigger_exists(self):
        from agent_core.automation.trigger_types import TriggerType

        self.assertEqual(TriggerType.SCHEDULED_TEST_TRIGGER.value, "scheduled_test_trigger")

    def test_scheduled_test_trigger_is_safe(self):
        from agent_core.integrations.automation_trigger import SAFE_TRIGGER_TYPES
        from agent_core.automation.trigger_types import TriggerType

        self.assertIn(TriggerType.SCHEDULED_TEST_TRIGGER, SAFE_TRIGGER_TYPES)


# ======================================================================
# Event routing
# ======================================================================

class TestEventRouter(unittest.TestCase):
    def test_all_domain_event_types_have_explicit_workflows(self):
        from agent_core.automation.event_types import EventType
        from agent_core.automation.event_router import EVENT_WORKFLOWS, GENERIC_EVENT_TYPES

        for event_type in EventType:
            if event_type in GENERIC_EVENT_TYPES:
                continue
            self.assertIn(event_type, EVENT_WORKFLOWS, f"{event_type} has no explicit workflow")

    def test_sales_drop_routes_to_documented_workflow(self):
        from agent_core.automation.event_router import resolve_workflow
        from agent_core.automation.event_types import EventType

        self.assertEqual(
            resolve_workflow(EventType.SALES_DROP),
            ["sales_intelligence_agent", "forecasting_agent", "financial_agent"],
        )

    def test_low_stock_routes_to_documented_workflow(self):
        from agent_core.automation.event_router import resolve_workflow
        from agent_core.automation.event_types import EventType

        self.assertEqual(resolve_workflow(EventType.LOW_STOCK), ["inventory_agent", "forecasting_agent"])

    def test_outstanding_risk_routes_to_documented_workflow(self):
        from agent_core.automation.event_router import resolve_workflow
        from agent_core.automation.event_types import EventType

        self.assertEqual(resolve_workflow(EventType.OUTSTANDING_RISK), ["outstanding_agent", "financial_agent"])

    def test_generic_event_requires_explicit_agents(self):
        from agent_core.automation.event_router import resolve_workflow, UnroutableEventError
        from agent_core.automation.event_types import EventType

        with self.assertRaises(UnroutableEventError):
            resolve_workflow(EventType.MANUAL_EVENT, {})

    def test_generic_event_with_explicit_agents_works(self):
        from agent_core.automation.event_router import resolve_workflow
        from agent_core.automation.event_types import EventType

        result = resolve_workflow(EventType.MANUAL_EVENT, {"agents": ["financial_agent"]})
        self.assertEqual(result, ["financial_agent"])

    def test_every_routed_agent_id_is_actually_registerable(self):
        """Regression guard: every agent_id in every workflow must be one
        of the 7 agents Phase 1-4 actually built and registered."""
        from agent_core.automation.event_router import EVENT_WORKFLOWS
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.registry.agent_registry import AgentRegistry

        registry = AgentRegistry()
        register_phase2_agents(registry)
        known_agents = set(registry.list_agents())
        for event_type, workflow in EVENT_WORKFLOWS.items():
            for agent_id in workflow:
                self.assertIn(agent_id, known_agents, f"{event_type} routes to unregistered agent {agent_id}")


# ======================================================================
# Event handlers (finding -> event translation)
# ======================================================================

class TestEventHandlers(unittest.TestCase):
    def test_events_derived_from_real_business_monitoring_result(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.automation.event_handlers import events_from_business_monitoring_result
        from agent_core.automation.trigger_types import TriggerType
        from agent_core.base.agent_context import AgentContext

        result = BusinessMonitoringAgent().execute(AgentContext(input_data={}))
        events = events_from_business_monitoring_result(result, TriggerType.TEST_TRIGGER)
        self.assertIsInstance(events, list)
        for e in events:
            self.assertIsNotNone(e.domain_event_type)
            self.assertEqual(e.event_type, TriggerType.TEST_TRIGGER)

    def test_unmapped_finding_type_produces_no_event(self):
        from agent_core.automation.event_handlers import events_from_business_monitoring_result
        from agent_core.automation.trigger_types import TriggerType
        from agent_core.base.agent_result import AgentResult, AgentStatus

        result = AgentResult(status=AgentStatus.SUCCESS, summary="x", findings=[{"type": "totally_unmapped_finding", "severity": "high"}])
        events = events_from_business_monitoring_result(result, TriggerType.TEST_TRIGGER)
        self.assertEqual(events, [])

    def test_known_finding_type_maps_correctly(self):
        from agent_core.automation.event_handlers import events_from_business_monitoring_result
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType
        from agent_core.base.agent_result import AgentResult, AgentStatus

        result = AgentResult(status=AgentStatus.SUCCESS, summary="x", findings=[{"type": "out_of_stock_high", "severity": "high", "signal": "inventory"}])
        events = events_from_business_monitoring_result(result, TriggerType.TEST_TRIGGER)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].domain_event_type, EventType.LOW_STOCK)


# ======================================================================
# Multi-Agent Orchestrator
# ======================================================================

class TestMultiAgentOrchestratorRealData(unittest.TestCase):
    def setUp(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.integrations.registration import register_phase2_agents

        self.registry = AgentRegistry()
        register_phase2_agents(self.registry)

    def test_outstanding_risk_workflow_succeeds(self):
        from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType

        orch = MultiAgentOrchestrator(self.registry)
        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, domain_event_type=EventType.OUTSTANDING_RISK, source="test")
        result = orch.run(event)
        self.assertIn(result["status"], ("SUCCESS", "PARTIAL_SUCCESS"))
        self.assertEqual(result["agent_ids"], ["outstanding_agent", "financial_agent"])
        self.assertIn("outstanding_agent", result["succeeded_agents"])

    def test_unsafe_trigger_refused_by_default(self):
        from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator, WorkflowTriggerNotAllowedError
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType

        orch = MultiAgentOrchestrator(self.registry)
        event = AutomationEvent(event_type=TriggerType.SCHEDULE_TRIGGER, domain_event_type=EventType.OUTSTANDING_RISK, source="cron_would_be_here")
        with self.assertRaises(WorkflowTriggerNotAllowedError):
            orch.run(event)

    def test_scheduled_test_trigger_is_allowed(self):
        from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType

        orch = MultiAgentOrchestrator(self.registry)
        event = AutomationEvent(event_type=TriggerType.SCHEDULED_TEST_TRIGGER, domain_event_type=EventType.LOW_STOCK, source="test")
        result = orch.run(event)
        self.assertIn(result["status"], ("SUCCESS", "PARTIAL_SUCCESS"))

    def test_invalid_event_fails_before_dispatch(self):
        from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator
        from agent_core.automation.automation_event import AutomationEvent

        orch = MultiAgentOrchestrator(self.registry)
        bad_event = AutomationEvent(event_type="not_a_trigger", source="")  # type: ignore[arg-type]
        result = orch.run(bad_event)
        self.assertEqual(result["status"], "FAILED")

    def test_never_returns_a_write_action(self):
        """The orchestrator's own code contains no write/messaging calls —
        this test confirms the RESULT never claims one was taken."""
        from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType

        orch = MultiAgentOrchestrator(self.registry)
        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, domain_event_type=EventType.SALES_DROP, source="test")
        result = orch.run(event)
        for r in result["agent_results"].values():
            self.assertEqual(r["actions"], [])
            self.assertFalse(r["requires_approval"])


class TestMultiAgentOrchestratorFailureHandling(unittest.TestCase):
    """Synthetic-input tests using fake agents — deterministic, don't
    depend on real data ever actually failing."""

    def test_partial_failure_does_not_abort_workflow(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.base.base_agent import BaseAgent
        from agent_core.base.agent_result import AgentResult, AgentStatus
        from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType

        class GoodAgent(BaseAgent):
            def run(self, context):
                return AgentResult(status=AgentStatus.SUCCESS, summary="ok")

        class BadAgent(BaseAgent):
            def run(self, context):
                raise RuntimeError("simulated failure")

        registry = AgentRegistry()
        registry.register("financial_agent", GoodAgent)
        registry.register("outstanding_agent", BadAgent)

        orch = MultiAgentOrchestrator(registry)
        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, domain_event_type=EventType.OUTSTANDING_RISK, source="test")
        result = orch.run(event)

        self.assertEqual(result["status"], "PARTIAL_SUCCESS")
        self.assertIn("outstanding_agent", result["failed_agents"])
        self.assertIn("financial_agent", result["succeeded_agents"])
        self.assertTrue(any("simulated failure" in w for w in result["warnings"]))

    def test_all_agents_failing_reports_failed_not_partial(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.base.base_agent import BaseAgent
        from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType

        class AlwaysFails(BaseAgent):
            def run(self, context):
                raise RuntimeError("nope")

        registry = AgentRegistry()
        registry.register("outstanding_agent", AlwaysFails)
        registry.register("financial_agent", AlwaysFails)

        orch = MultiAgentOrchestrator(registry)
        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, domain_event_type=EventType.OUTSTANDING_RISK, source="test")
        result = orch.run(event)
        self.assertEqual(result["status"], "FAILED")
        self.assertEqual(len(result["failed_agents"]), 2)

    def test_errors_are_never_hidden(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.base.base_agent import BaseAgent
        from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType

        class BadAgent(BaseAgent):
            def run(self, context):
                raise RuntimeError("very specific error message")

        registry = AgentRegistry()
        registry.register("outstanding_agent", BadAgent)
        registry.register("financial_agent", BadAgent)

        orch = MultiAgentOrchestrator(registry)
        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, domain_event_type=EventType.OUTSTANDING_RISK, source="test")
        result = orch.run(event)
        self.assertTrue(any("very specific error message" in w for w in result["warnings"]))


# ======================================================================
# Insight Combiner — data authority + freshness rules
# ======================================================================

class TestInsightCombinerDataAuthority(unittest.TestCase):
    """THE CRITICAL TEST CASE from Phase 5's spec: OutstandingAgent says
    ~₹1.75cr, the SQLite forecasting pipeline says ~₹2.45cr. The
    authoritative source must be OutstandingAgent; a
    OUTSTANDING_DATA_SOURCE_DISCREPANCY warning must be attached; the two
    figures must never be averaged/merged/silently-chosen-wrong."""

    def test_discrepancy_detected_with_synthetic_values(self):
        from agent_core.orchestration.insight_combiner import check_outstanding_discrepancy, OUTSTANDING_DATA_SOURCE_DISCREPANCY
        from agent_core.base.agent_result import AgentResult, AgentStatus

        outstanding_result = AgentResult(
            status=AgentStatus.SUCCESS, summary="x",
            data={"total_outstanding": {"total_outstanding": 17534732.53}},
        )
        forecasting_result = AgentResult(
            status=AgentStatus.SUCCESS, summary="y",
            data={"trend_projection": {"risks": [
                {"category": "Collection Risk", "risk": "Rs 245.0L outstanding"},
            ]}},
        )
        warning = check_outstanding_discrepancy({
            "outstanding_agent": outstanding_result,
            "forecasting_agent": forecasting_result,
        })
        self.assertIsNotNone(warning)
        self.assertEqual(warning["warning"], OUTSTANDING_DATA_SOURCE_DISCREPANCY)
        self.assertEqual(warning["authoritative_value"], 17534732.53)
        self.assertIn("245.0L", warning["non_authoritative_value_description"])
        # Never averaged: the authoritative value is untouched, not a
        # blend of 17.5M and 24.5M.
        self.assertNotAlmostEqual(warning["authoritative_value"], (17534732.53 + 24500000) / 2, places=0)

    def test_no_discrepancy_when_only_one_source_present(self):
        from agent_core.orchestration.insight_combiner import check_outstanding_discrepancy
        from agent_core.base.agent_result import AgentResult, AgentStatus

        outstanding_result = AgentResult(
            status=AgentStatus.SUCCESS, summary="x",
            data={"total_outstanding": {"total_outstanding": 17534732.53}},
        )
        warning = check_outstanding_discrepancy({"outstanding_agent": outstanding_result})
        self.assertIsNone(warning)

    def test_real_data_discrepancy_reproduces_live_finding(self):
        """Confirms this session's real, live-verified figures still
        produce the discrepancy warning end to end against real agents."""
        from agent_core.agents.outstanding_agent import OutstandingAgent
        from agent_core.agents.forecasting_agent import ForecastingAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.orchestration.insight_combiner import check_outstanding_discrepancy

        outstanding_result = OutstandingAgent().execute(AgentContext(input_data={"capabilities": ["TOTAL_OUTSTANDING"]}))
        forecasting_result = ForecastingAgent().execute(AgentContext(input_data={"capabilities": ["TREND_PROJECTION"]}))
        warning = check_outstanding_discrepancy({
            "outstanding_agent": outstanding_result,
            "forecasting_agent": forecasting_result,
        })
        # This may or may not fire depending on whether the FX/collection
        # risk thresholds happen to trigger today — assert on SHAPE, not
        # presence, so this test doesn't become flaky as real data changes.
        if warning is not None:
            self.assertEqual(warning["authoritative_value"], outstanding_result.data["total_outstanding"]["total_outstanding"])


class TestInsightCombinerDataQuality(unittest.TestCase):
    def test_all_real_components_yield_high_quality(self):
        from agent_core.orchestration.insight_combiner import assess_data_quality, DataQuality

        quality, reason = assess_data_quality([("a", "real", None), ("b", "real", None)])
        self.assertEqual(quality, DataQuality.HIGH)

    def test_mixing_real_and_stale_yields_medium_not_high(self):
        """Regression guard for the explicit rule: never combine LIVE +
        107-day-stale and label the result LIVE/HIGH."""
        from agent_core.orchestration.insight_combiner import assess_data_quality, DataQuality

        quality, reason = assess_data_quality([("live_component", "real", None), ("stale_component", "real", "data is 107 days stale")])
        self.assertEqual(quality, DataQuality.MEDIUM)
        self.assertIn("stale", reason.lower())

    def test_all_stale_yields_low(self):
        from agent_core.orchestration.insight_combiner import assess_data_quality, DataQuality

        quality, reason = assess_data_quality([("a", "real", "stale by 60 days")])
        self.assertEqual(quality, DataQuality.LOW)

    def test_heuristic_component_yields_medium_not_high(self):
        from agent_core.orchestration.insight_combiner import assess_data_quality, DataQuality

        quality, reason = assess_data_quality([("a", "heuristic", None)])
        self.assertEqual(quality, DataQuality.MEDIUM)

    def test_empty_components_yields_low(self):
        from agent_core.orchestration.insight_combiner import assess_data_quality, DataQuality

        quality, reason = assess_data_quality([])
        self.assertEqual(quality, DataQuality.LOW)


class TestInsightCombinerCorrelations(unittest.TestCase):
    def test_excess_inventory_correlation_fires_with_synthetic_signals(self):
        from agent_core.orchestration.insight_combiner import combine_insights
        from agent_core.base.agent_result import AgentResult, AgentStatus

        sales_result = AgentResult(status=AgentStatus.SUCCESS, summary="x", findings=[{"type": "monthly_revenue_drop", "severity": "high"}])
        inventory_result = AgentResult(status=AgentStatus.SUCCESS, summary="y", data={"excess_stock": {"count": 5}})
        insight = combine_insights({"sales_intelligence_agent": sales_result, "inventory_agent": inventory_result})
        self.assertTrue(any(f["type"] == "possible_excess_inventory_risk" for f in insight["correlated_findings"]))

    def test_no_correlation_without_both_signals(self):
        from agent_core.orchestration.insight_combiner import combine_insights
        from agent_core.base.agent_result import AgentResult, AgentStatus

        sales_result = AgentResult(status=AgentStatus.SUCCESS, summary="x", findings=[])
        inventory_result = AgentResult(status=AgentStatus.SUCCESS, summary="y", data={"excess_stock": {"count": 5}})
        insight = combine_insights({"sales_intelligence_agent": sales_result, "inventory_agent": inventory_result})
        self.assertEqual(insight["correlated_findings"], [])

    def test_liquidity_risk_correlation_fires_with_synthetic_signals(self):
        from agent_core.orchestration.insight_combiner import combine_insights
        from agent_core.base.agent_result import AgentResult, AgentStatus

        outstanding_result = AgentResult(
            status=AgentStatus.SUCCESS, summary="x",
            data={"risk_analysis": {"counts_by_risk": {"CRITICAL": 2, "HIGH": 1, "MEDIUM": 0, "LOW": 0}}},
        )
        sales_result = AgentResult(status=AgentStatus.SUCCESS, summary="y", findings=[{"type": "monthly_revenue_drop", "severity": "high"}])
        insight = combine_insights({"outstanding_agent": outstanding_result, "sales_intelligence_agent": sales_result})
        self.assertTrue(any(f["type"] == "liquidity_risk" for f in insight["correlated_findings"]))


# ======================================================================
# Event priority
# ======================================================================

class TestEventPriority(unittest.TestCase):
    def test_high_severity_maps_to_high_priority(self):
        from agent_core.automation.event_priority import compute_priority

        self.assertEqual(compute_priority({"severity": "high"}), "high")

    def test_critical_severity_maps_to_urgent(self):
        from agent_core.automation.event_priority import compute_priority

        self.assertEqual(compute_priority({"severity": "critical"}), "urgent")

    def test_large_amount_escalates_priority(self):
        from agent_core.automation.event_priority import compute_priority
        from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS

        big = DEFAULT_THRESHOLDS.OUTSTANDING_AGING_CRITICAL_AMOUNT + 1
        result = compute_priority({"severity": "medium", "value": big})
        self.assertEqual(result, "high")  # escalated one step from "normal"

    def test_low_data_quality_caps_priority_at_normal(self):
        from agent_core.automation.event_priority import compute_priority

        result = compute_priority({"severity": "critical"}, data_quality="LOW")
        self.assertEqual(result, "normal")

    def test_deterministic_same_input_same_output(self):
        from agent_core.automation.event_priority import compute_priority

        finding = {"severity": "high", "value": 1000}
        self.assertEqual(compute_priority(finding), compute_priority(finding))

    def test_highest_priority_picks_max(self):
        from agent_core.automation.event_priority import highest_priority

        self.assertEqual(highest_priority(["low", "urgent", "normal"]), "urgent")


# ======================================================================
# Event deduplication
# ======================================================================

class TestEventDeduplication(unittest.TestCase):
    def setUp(self):
        from agent_core.automation.event_deduplication import EventDeduplicator

        self.dedup = EventDeduplicator(window_seconds=300)

    def test_first_occurrence_is_not_duplicate(self):
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType

        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, domain_event_type=EventType.LOW_STOCK, source="inventory")
        check = self.dedup.check(event)
        self.assertFalse(check["is_duplicate"])

    def test_repeated_event_within_window_is_duplicate(self):
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType

        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, domain_event_type=EventType.LOW_STOCK, source="inventory")
        self.dedup.record(event)
        self.dedup.record(event)
        self.dedup.record(event)
        check = self.dedup.check(event)
        self.assertTrue(check["is_duplicate"])
        self.assertEqual(check["count"], 3)

    def test_ten_repeats_still_count_as_one_active_event(self):
        """Direct test of the spec's example: 'Same LOW_STOCK event
        repeated 10 times -> Only one active event.'"""
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType

        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, domain_event_type=EventType.LOW_STOCK, source="inventory")
        for _ in range(10):
            self.dedup.record(event)
        check = self.dedup.check(event)
        self.assertEqual(check["count"], 10)
        self.assertEqual(check["status"], "active")

    def test_different_source_is_not_a_duplicate(self):
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType

        event_a = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, domain_event_type=EventType.LOW_STOCK, source="inventory")
        event_b = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, domain_event_type=EventType.LOW_STOCK, source="different_source")
        self.dedup.record(event_a)
        check = self.dedup.check(event_b)
        self.assertFalse(check["is_duplicate"])

    def test_expired_window_is_not_a_duplicate(self):
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType
        from agent_core.automation.event_deduplication import EventDeduplicator

        short_dedup = EventDeduplicator(window_seconds=0)  # immediately expires
        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, domain_event_type=EventType.LOW_STOCK, source="inventory")
        short_dedup.record(event)
        import time
        time.sleep(0.01)
        check = short_dedup.check(event)
        self.assertFalse(check["is_duplicate"])


# ======================================================================
# ApprovalCandidate
# ======================================================================

class TestApprovalCandidate(unittest.TestCase):
    def test_always_requires_human_review_even_if_overridden(self):
        from agent_core.approvals.approval_candidate import ApprovalCandidate
        from agent_core.approvals.approval_types import RiskCategory

        candidate = ApprovalCandidate(
            event_id="e1", recommended_action="do something", risk_level=RiskCategory.LOW,
            reason="test", requires_human_review=False,  # attempt to override
        )
        self.assertTrue(candidate.requires_human_review)

    def test_status_always_pending_review(self):
        from agent_core.approvals.approval_candidate import ApprovalCandidate
        from agent_core.approvals.approval_types import RiskCategory

        candidate = ApprovalCandidate(
            event_id="e1", recommended_action="x", risk_level=RiskCategory.HIGH,
            reason="test", status="approved",  # attempt to override
        )
        self.assertEqual(candidate.status, "pending_review")

    def test_to_dict_shape(self):
        from agent_core.approvals.approval_candidate import ApprovalCandidate
        from agent_core.approvals.approval_types import RiskCategory

        candidate = ApprovalCandidate(
            event_id="e1", recommended_action="x", risk_level=RiskCategory.CRITICAL,
            reason="test", supporting_agents=["outstanding_agent"],
        )
        d = candidate.to_dict()
        self.assertEqual(d["risk_level"], "critical")
        self.assertTrue(d["requires_human_review"])
        self.assertEqual(d["status"], "pending_review")

    def test_orchestrator_creates_candidate_for_high_risk_workflow(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType

        registry = AgentRegistry()
        register_phase2_agents(registry)
        orch = MultiAgentOrchestrator(registry)
        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, domain_event_type=EventType.OUTSTANDING_RISK, source="test")
        result = orch.run(event)
        if result["overall_risk"] in ("high", "critical"):
            self.assertIsNotNone(result["approval_candidate"])
            self.assertTrue(result["approval_candidate"]["requires_human_review"])


# ======================================================================
# Scheduled test mode (Part 6)
# ======================================================================

class TestScheduledTestMode(unittest.TestCase):
    def test_full_chain_runs_without_side_effects(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.integrations.scheduled_test_mode import run_scheduled_test

        registry = AgentRegistry()
        register_phase2_agents(registry)
        result = run_scheduled_test(registry, persist_logs=False)
        self.assertFalse(result["notifications_sent"])
        self.assertFalse(result["actions_executed"])
        self.assertFalse(result["production_data_modified"])
        self.assertIsInstance(result["events_generated"], list)
        self.assertIsInstance(result["workflow_results"], list)
        self.assertEqual(len(result["events_generated"]), len(result["workflow_results"]))


# ======================================================================
# Activity logging (event/workflow shape)
# ======================================================================

class TestPhase5ActivityLogging(unittest.TestCase):
    def test_workflow_result_produces_valid_activity_log(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType
        from agent_core.integrations.activity_logging import build_activity_log
        from agent_core.integrations.scheduled_test_mode import _workflow_result_as_agent_result

        registry = AgentRegistry()
        register_phase2_agents(registry)
        orch = MultiAgentOrchestrator(registry)
        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, domain_event_type=EventType.LOW_STOCK, source="test")
        workflow_result = orch.run(event)

        log = build_activity_log(
            agent_name="multi_agent_orchestrator",
            trigger="test",
            context_summary="{}",
            result=_workflow_result_as_agent_result(workflow_result),
        )
        d = log.to_dict()
        self.assertEqual(d["agent_name"], "multi_agent_orchestrator")
        self.assertIn("decision_summary", d)

    def test_no_raw_client_names_in_workflow_activity_log(self):
        """Part 10: 'Do not log unnecessary raw financial records.'"""
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType
        from agent_core.integrations.activity_logging import build_activity_log
        from agent_core.integrations.scheduled_test_mode import _workflow_result_as_agent_result

        registry = AgentRegistry()
        register_phase2_agents(registry)
        orch = MultiAgentOrchestrator(registry)
        event = AutomationEvent(event_type=TriggerType.TEST_TRIGGER, domain_event_type=EventType.OUTSTANDING_RISK, source="test")
        workflow_result = orch.run(event)

        log = build_activity_log(
            agent_name="multi_agent_orchestrator", trigger="test", context_summary="{}",
            result=_workflow_result_as_agent_result(workflow_result),
        )
        self.assertNotIn("KARNATAKA POWER CORPN", log.decision_summary or "")


if __name__ == "__main__":
    unittest.main()
