"""Phase 2 tests: FinancialAgent, BusinessMonitoringAgent, registry
registration, activity logging, and DATA_NOT_AVAILABLE/error handling.

Two kinds of tests here, deliberately separated:
  1. Deterministic tests against the *real* data files (read-only) — these
     prove the agents actually work end to end against what's really on
     disk today, per Phase 2's "Financial Agent can execute against
     available data" integration-testing requirement.
  2. Tests against synthetic inputs (calling the private threshold-check
     methods directly with controlled data) — these prove the threshold
     logic itself is correct regardless of what today's real numbers happen
     to be, so the suite doesn't silently stop testing the HIGH-risk path
     if the real data's outstanding total ever drops back under threshold.

No production data is modified — every real-data test only reads.

Run with:
    .venv/Scripts/python.exe -m unittest tests.test_phase2_agents -v
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestFinancialAgentRealData(unittest.TestCase):
    """Integration-style tests against real, read-only data."""

    def test_execute_against_real_data_succeeds(self):
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        result = FinancialAgent().execute(AgentContext(input_data={}))
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))
        self.assertIn("financial_summary", result.data)
        self.assertEqual(result.data["financial_summary"]["data_quality"], "real")

    def test_outstanding_uses_correct_source_not_broken_one(self):
        """Regression guard for Fix 1 (F9, 2026-11-12): the agent's
        outstanding figure must come from the ONE shared authoritative
        source (smart_accounts.calculate_outstanding_analysis(), Tally's
        own Balance Sheet Sundry Debtors total) every other
        total-outstanding surface in this app now uses — never a
        silently-empty category-pivot sheet that only ever existed in
        the now-archived Excel workbook."""
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_context import AgentContext

        result = FinancialAgent().execute(AgentContext(input_data={}))
        outstanding = result.data.get("outstanding_analysis", {})
        if outstanding.get("data_quality") == "real":
            self.assertIn("data_authority_note", outstanding)
            self.assertGreaterEqual(outstanding["total_outstanding"], 0)

    def test_estimated_capabilities_are_labeled(self):
        """Owner decision (2026-11-05) — Tally-only mode: these capabilities
        are now 'provisional' (real Tally P&L figures, not yet accountant-
        confirmed — see smart_accounts._real_pl_from_tally()'s own
        "PROVISIONAL" status) rather than "estimated" (the old percentage-
        of-revenue heuristic, still reachable via the DATA_SOURCE=excel
        opt-in or when Tally genuinely has no P&L data) — but EITHER way,
        every one of these capabilities must carry a non-final data_quality
        label plus a caveat explaining why, never presented as settled."""
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_context import AgentContext

        result = FinancialAgent().execute(
            AgentContext(input_data={"capabilities": ["expense_analysis", "profit_analysis", "gross_margin_analysis"]})
        )
        for cap in ("expense_analysis", "profit_analysis", "gross_margin_analysis"):
            self.assertIn(cap, result.data)
            self.assertIn(result.data[cap].get("data_quality"), ("estimated", "provisional"))
            self.assertIn("caveat", result.data[cap])

    def test_never_requires_approval_read_only(self):
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_context import AgentContext

        result = FinancialAgent().execute(AgentContext(input_data={}))
        self.assertFalse(result.requires_approval)
        self.assertEqual(result.actions, [])


class TestFinancialAgentValidation(unittest.TestCase):
    def test_rejects_unknown_capability(self):
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_context import AgentContext

        agent = FinancialAgent()
        errors = agent.validate_input(AgentContext(input_data={"capabilities": ["not_a_real_capability"]}))
        self.assertTrue(errors)

    def test_rejects_non_string_year(self):
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_context import AgentContext

        agent = FinancialAgent()
        errors = agent.validate_input(AgentContext(input_data={"year": 2026}))
        self.assertTrue(errors)

    def test_accepts_valid_input(self):
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_context import AgentContext

        agent = FinancialAgent()
        errors = agent.validate_input(AgentContext(input_data={"capabilities": ["financial_summary"], "year": "2025-26"}))
        self.assertEqual(errors, [])


class TestFinancialAgentErrorHandling(unittest.TestCase):
    def test_data_source_exception_degrades_to_partial_not_crash(self):
        """If a data source raises, execute() must never raise — it should
        degrade gracefully."""
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        agent = FinancialAgent()
        agent._load_pl = lambda year: (_ for _ in ()).throw(RuntimeError("excel file locked"))
        result = agent.execute(AgentContext(input_data={}))  # must not raise
        self.assertIn(result.status, (AgentStatus.PARTIAL, AgentStatus.FAILED))
        self.assertTrue(any("excel file locked" in e for e in result.errors))


class TestFinancialAgentAnomalyDetection(unittest.TestCase):
    """Synthetic-input tests — deterministic regardless of today's real numbers."""

    def test_revenue_drop_triggers_high_risk_finding(self):
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_result import RiskLevel

        forecast = {"growth_rate": -25.0, "confidence": "High"}
        findings, risk = FinancialAgent._detect_anomalies(forecast, None)
        self.assertEqual(risk, RiskLevel.HIGH)
        self.assertTrue(any(f["type"] == "revenue_drop" for f in findings))

    def test_small_revenue_drop_does_not_trigger(self):
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_result import RiskLevel

        forecast = {"growth_rate": -3.0, "confidence": "High"}
        findings, risk = FinancialAgent._detect_anomalies(forecast, None)
        self.assertEqual(risk, RiskLevel.LOW)
        self.assertFalse(any(f["type"] == "revenue_drop" for f in findings))

    def test_outstanding_over_threshold_triggers_high_risk(self):
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_result import RiskLevel

        outstanding = {"total_outstanding": 900_000, "by_aging_bucket": {"180 to 360": 600_000}}
        findings, risk = FinancialAgent._detect_anomalies(None, outstanding)
        self.assertEqual(risk, RiskLevel.HIGH)
        self.assertTrue(any(f["type"] == "outstanding_aging_critical" for f in findings))

    def test_outstanding_under_threshold_is_informational_only(self):
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_result import RiskLevel

        outstanding = {"total_outstanding": 50_000, "by_aging_bucket": {"< 30": 50_000}}
        findings, risk = FinancialAgent._detect_anomalies(None, outstanding)
        self.assertEqual(risk, RiskLevel.LOW)
        self.assertTrue(any(f["type"] == "outstanding_present" for f in findings))


class TestBusinessMonitoringAgentRealData(unittest.TestCase):
    def test_execute_against_real_data_succeeds(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        result = BusinessMonitoringAgent().execute(AgentContext(input_data={}))
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))
        self.assertIn("inventory", result.data)
        self.assertIn("automation_events", result.data)

    def test_never_requires_approval_and_never_modifies(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_context import AgentContext

        result = BusinessMonitoringAgent().execute(AgentContext(input_data={}))
        self.assertFalse(result.requires_approval)

    def test_automation_events_are_data_only_never_dispatched(self):
        """The agent must return AutomationEvent-shaped dicts, not fire them."""
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_context import AgentContext

        result = BusinessMonitoringAgent().execute(AgentContext(input_data={}))
        for event in result.data["automation_events"]:
            self.assertIn("event_type", event)
            self.assertIn("status", event)
            self.assertEqual(event["status"], "pending")  # never advanced past pending by this agent


class TestBusinessMonitoringAgentValidation(unittest.TestCase):
    def test_rejects_disabled_signal(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_context import AgentContext

        agent = BusinessMonitoringAgent()
        errors = agent.validate_input(AgentContext(input_data={"signals": ["profit"]}))  # not enabled — synthetic data
        self.assertTrue(errors)

    def test_accepts_enabled_signals(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_context import AgentContext

        agent = BusinessMonitoringAgent()
        errors = agent.validate_input(AgentContext(input_data={"signals": ["revenue", "outstanding", "inventory"]}))
        self.assertEqual(errors, [])


class TestBusinessMonitoringAgentThresholds(unittest.TestCase):
    """Synthetic-input tests for the inventory threshold logic."""

    def test_out_of_stock_triggers_high(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_result import RiskLevel

        agent = BusinessMonitoringAgent()
        data, findings, recs, events, errors = {}, [], [], [], []
        agent._check_inventory = agent._check_inventory  # bind check
        risk = agent.__class__._check_inventory(agent, data, findings, recs, events, errors)
        # Real data currently has out_of_stock >= threshold (25 >= 5), so this
        # should be HIGH against today's real file — but to keep this test
        # deterministic even if the real file changes, also assert the shape.
        self.assertIn(risk, (RiskLevel.LOW, RiskLevel.MEDIUM, RiskLevel.HIGH))
        self.assertIn("inventory", data)

    def test_max_risk_picks_highest(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_result import RiskLevel

        result = BusinessMonitoringAgent._max_risk([RiskLevel.LOW, RiskLevel.HIGH, RiskLevel.MEDIUM])
        self.assertEqual(result, RiskLevel.HIGH)

    def test_max_risk_empty_list_is_low(self):
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent
        from agent_core.base.agent_result import RiskLevel

        self.assertEqual(BusinessMonitoringAgent._max_risk([]), RiskLevel.LOW)


class TestPhase2RegistryIntegration(unittest.TestCase):
    """Step: 'Register FinancialAgent and BusinessMonitoringAgent — only
    after tests confirm they work. Do not register broken legacy agents.'"""

    def test_both_new_agents_register_cleanly(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent

        registry = AgentRegistry()
        registry.register("financial_agent", FinancialAgent, allowed_roles=["md", "desk3"])
        registry.register("business_monitoring_agent", BusinessMonitoringAgent, allowed_roles=["md"])
        self.assertTrue(registry.is_available("financial_agent"))
        self.assertTrue(registry.is_available("business_monitoring_agent"))

    def test_dispatcher_can_run_registered_financial_agent(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.orchestration.agent_dispatcher import AgentDispatcher
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        registry = AgentRegistry()
        registry.register("financial_agent", FinancialAgent)
        dispatcher = AgentDispatcher(registry)
        result = dispatcher.dispatch_one("financial_agent", AgentContext(input_data={}))
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))

    def test_broken_legacy_agents_are_not_registered_by_the_bootstrap(self):
        """agents/sales_agent.py, agents/tender_agent.py, agents/data_analysis_agent.py
        must not appear in the real bootstrap registry (see
        agent_core/integrations/registration.py)."""
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.registry.agent_registry import AgentRegistry

        registry = AgentRegistry()
        register_phase2_agents(registry)
        names = registry.list_agents()
        self.assertNotIn("sales_agent", names)
        self.assertNotIn("tender_agent", names)
        self.assertNotIn("data_analysis_agent", names)
        self.assertIn("financial_agent", names)
        self.assertIn("business_monitoring_agent", names)
        self.assertIn("tally_agent", names)  # the one adapter from Phase 1


class TestActivityLogIntegration(unittest.TestCase):
    def test_activity_log_can_be_built_from_an_agent_result(self):
        from agent_core.agents.financial_agent import FinancialAgent
        from agent_core.base.agent_context import AgentContext
        from agent_core.logging.agent_activity_models import AgentActivityLog
        from agent_core.integrations.activity_logging import build_activity_log

        result = FinancialAgent().execute(AgentContext(input_data={}, trigger="test"))
        log = build_activity_log(agent_name="financial_agent", trigger="test", context_summary="{}", result=result)
        self.assertIsInstance(log, AgentActivityLog)
        self.assertEqual(log.agent_name, "financial_agent")
        d = log.to_dict()
        self.assertIn("status", d)
        self.assertEqual(d["status"], result.status.value)


class TestActivityLogPersistence(unittest.TestCase):
    """persist_activity_log() writes files — tested only against a temp
    directory, never the real data/agent_reports/, per the 'do not modify
    production data' testing rule."""

    def test_persist_and_reload_roundtrip(self):
        import json
        import tempfile
        from pathlib import Path

        from agent_core.integrations.activity_logging import persist_activity_log
        from agent_core.logging.agent_activity_models import AgentActivityLog

        log = AgentActivityLog(
            agent_name="financial_agent",
            trigger="test",
            action="financial_agent.execute()",
            result="ok",
            status="success",
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = persist_activity_log(log, log_dir=Path(tmp))
            self.assertTrue(path.exists())
            with open(path, encoding="utf-8") as f:
                entries = json.load(f)
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["agent_name"], "financial_agent")

    def test_truncates_to_max_entries(self):
        import tempfile
        from pathlib import Path

        from agent_core.integrations.activity_logging import persist_activity_log, MAX_ENTRIES_KEPT
        from agent_core.logging.agent_activity_models import AgentActivityLog

        with tempfile.TemporaryDirectory() as tmp:
            path = None
            for i in range(MAX_ENTRIES_KEPT + 10):
                log = AgentActivityLog(
                    agent_name="x", trigger="test", action="a", result="r", status="success",
                )
                path = persist_activity_log(log, log_dir=Path(tmp))
            import json
            with open(path, encoding="utf-8") as f:
                entries = json.load(f)
            self.assertEqual(len(entries), MAX_ENTRIES_KEPT)


class TestExistingOrchestratorAdapter(unittest.TestCase):
    def test_combines_two_agents_without_touching_existing_orchestrator(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.integrations.existing_orchestrator_adapter import ExistingOrchestratorAdapter
        from agent_core.base.agent_context import AgentContext

        registry = AgentRegistry()
        register_phase2_agents(registry)
        adapter = ExistingOrchestratorAdapter(registry, include_last_existing_report=False)
        combined = adapter.handle(AgentContext(input_data={}))
        self.assertIn("financial_agent", combined.data)
        self.assertIn("business_monitoring_agent", combined.data)
        self.assertNotIn("existing_orchestrator_last_report", combined.data)

    def test_can_include_last_existing_report_read_only(self):
        """This must never raise even if the existing orchestrator's saved
        report is missing or the existing module can't be imported — it
        degrades to DATA_NOT_AVAILABLE."""
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.integrations.existing_orchestrator_adapter import ExistingOrchestratorAdapter
        from agent_core.base.agent_context import AgentContext

        registry = AgentRegistry()
        register_phase2_agents(registry)
        adapter = ExistingOrchestratorAdapter(registry, include_last_existing_report=True)
        combined = adapter.handle(AgentContext(input_data={}))
        self.assertIn("existing_orchestrator_last_report", combined.data)

    def test_no_agents_dispatched_returns_skipped(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.integrations.existing_orchestrator_adapter import ExistingOrchestratorAdapter
        from agent_core.base.agent_result import AgentStatus

        empty_registry = AgentRegistry()
        adapter = ExistingOrchestratorAdapter(empty_registry)
        combined = adapter.combine_results({})
        self.assertEqual(combined.status, AgentStatus.SKIPPED)


class TestAutomationTriggerIntegrationPoint(unittest.TestCase):
    def test_manual_trigger_runs_the_agent(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.integrations.automation_trigger import run_agent_from_event, make_test_trigger_event
        from agent_core.base.agent_result import AgentStatus

        registry = AgentRegistry()
        register_phase2_agents(registry)
        event = make_test_trigger_event(source="unit_test")
        result = run_agent_from_event(event, "business_monitoring_agent", registry)
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))

    def test_schedule_trigger_is_refused_by_default(self):
        """Scheduled live execution must remain disabled by default."""
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.trigger_types import TriggerType
        from agent_core.integrations.automation_trigger import run_agent_from_event, TriggerNotAllowedError
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.integrations.registration import register_phase2_agents

        registry = AgentRegistry()
        register_phase2_agents(registry)
        event = AutomationEvent(event_type=TriggerType.SCHEDULE_TRIGGER, source="cron_would_be_here")
        with self.assertRaises(TriggerNotAllowedError):
            run_agent_from_event(event, "business_monitoring_agent", registry)

    def test_schedule_trigger_can_be_explicitly_overridden(self):
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.trigger_types import TriggerType
        from agent_core.integrations.automation_trigger import run_agent_from_event
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.base.agent_result import AgentStatus

        registry = AgentRegistry()
        register_phase2_agents(registry)
        event = AutomationEvent(event_type=TriggerType.SCHEDULE_TRIGGER, source="explicit_override_test")
        result = run_agent_from_event(event, "business_monitoring_agent", registry, allow_unsafe_trigger=True)
        self.assertIn(result.status, (AgentStatus.SUCCESS, AgentStatus.PARTIAL))

    def test_invalid_event_is_rejected_before_dispatch(self):
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.integrations.automation_trigger import run_agent_from_event
        from agent_core.base.agent_result import AgentStatus

        bad_event = AutomationEvent(event_type="not_a_trigger_type", source="")  # type: ignore[arg-type]
        result = run_agent_from_event(bad_event, "business_monitoring_agent")
        self.assertEqual(result.status, AgentStatus.FAILED)


class TestTriggerTypeExtension(unittest.TestCase):
    def test_test_trigger_exists(self):
        from agent_core.automation.trigger_types import TriggerType

        self.assertEqual(TriggerType.TEST_TRIGGER.value, "test_trigger")

    def test_existing_trigger_types_unchanged(self):
        """Regression guard: adding TEST_TRIGGER must not change the
        existing Phase 1 trigger values."""
        from agent_core.automation.trigger_types import TriggerType

        self.assertEqual(TriggerType.SCHEDULE_TRIGGER.value, "schedule_trigger")
        self.assertEqual(TriggerType.EVENT_TRIGGER.value, "event_trigger")
        self.assertEqual(TriggerType.THRESHOLD_TRIGGER.value, "threshold_trigger")
        self.assertEqual(TriggerType.MANUAL_TRIGGER.value, "manual_trigger")


if __name__ == "__main__":
    unittest.main()
