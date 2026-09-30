"""Phase 1 tests for the agent_core/ foundation.

Uses only stdlib unittest (pytest is not installed in this environment and
Phase 1 avoids adding new dependencies for a foundation this small).

Run with:
    .venv/Scripts/python.exe -m unittest tests.test_agent_core -v
from the repository root.

Scope note: TallyAgentAdapter is tested structurally only (validate_input,
metadata, registry wiring). Its run() method is NOT invoked here because
doing so would require a live Anthropic API key and a live Tally connection
(neither of which this test suite should depend on) — see
PHASE1_COMPLETION_REPORT.md for this explicitly documented limitation.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestImports(unittest.TestCase):
    """Step 14: 'Import works' for every new Agent Core component."""

    def test_top_level_package_imports(self):
        import agent_core  # noqa: F401

    def test_base_package_imports(self):
        from agent_core.base import AgentContext, AgentResult, AgentStatus, RiskLevel, BaseAgent  # noqa: F401

    def test_registry_package_imports(self):
        from agent_core.registry import AgentRegistry, get_registry  # noqa: F401

    def test_orchestration_package_imports(self):
        from agent_core.orchestration import AgentDispatcher, OrchestratorInterface  # noqa: F401

    def test_automation_package_imports(self):
        from agent_core.automation import AutomationEvent, TriggerType  # noqa: F401

    def test_approvals_package_imports(self):
        from agent_core.approvals import RiskCategory, ActionType, requires_approval  # noqa: F401

    def test_logging_package_imports(self):
        from agent_core.logging import AgentActivityLog  # noqa: F401

    def test_adapters_package_imports_without_anthropic_client(self):
        """Importing the adapter must NOT require ANTHROPIC_API_KEY / a live
        anthropic client — that import is lazy, deferred to run()."""
        from agent_core.adapters import TallyAgentAdapter  # noqa: F401


class TestAgentResult(unittest.TestCase):
    def test_success_result_is_ok(self):
        from agent_core.base.agent_result import AgentResult, AgentStatus

        result = AgentResult(status=AgentStatus.SUCCESS, summary="done")
        self.assertTrue(result.is_ok())
        self.assertEqual(result.errors, [])

    def test_failed_result_is_not_ok(self):
        from agent_core.base.agent_result import AgentResult, AgentStatus

        result = AgentResult(status=AgentStatus.FAILED, summary="broke", errors=["bad input"])
        self.assertFalse(result.is_ok())

    def test_to_dict_shape(self):
        from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel

        result = AgentResult(
            status=AgentStatus.SUCCESS,
            summary="ok",
            data={"x": 1},
            recommendations=["do y"],
            actions=[{"type": "alert"}],
            risk_level=RiskLevel.HIGH,
            requires_approval=True,
        )
        d = result.to_dict()
        self.assertEqual(d["status"], "success")
        self.assertEqual(d["risk_level"], "high")
        self.assertTrue(d["requires_approval"])
        self.assertEqual(d["data"], {"x": 1})


class TestAgentContext(unittest.TestCase):
    def test_get_with_default(self):
        from agent_core.base.agent_context import AgentContext

        ctx = AgentContext(input_data={"query": "hello"})
        self.assertEqual(ctx.get("query"), "hello")
        self.assertIsNone(ctx.get("missing"))
        self.assertEqual(ctx.get("missing", "fallback"), "fallback")

    def test_default_trigger_is_manual(self):
        from agent_core.base.agent_context import AgentContext

        ctx = AgentContext()
        self.assertEqual(ctx.trigger, "manual")
        self.assertTrue(ctx.request_id)  # non-empty uuid string


class _DummyAgent:
    """A minimal concrete BaseAgent used only by these tests."""

    def __new__(cls):
        from agent_core.base.base_agent import BaseAgent
        from agent_core.base.agent_result import AgentResult, AgentStatus

        class DummyAgent(BaseAgent):
            agent_id = "dummy"
            agent_name = "Dummy Agent"

            def validate_input(self, context):
                if not context.get("required_field"):
                    return ["required_field is missing"]
                return []

            def run(self, context):
                return AgentResult(status=AgentStatus.SUCCESS, summary="dummy ran")

        return DummyAgent()


class _CrashingAgent:
    def __new__(cls):
        from agent_core.base.base_agent import BaseAgent

        class CrashingAgent(BaseAgent):
            agent_id = "crashing"
            agent_name = "Crashing Agent"

            def run(self, context):
                raise RuntimeError("boom")

        return CrashingAgent()


class TestBaseAgent(unittest.TestCase):
    def test_execute_success_path(self):
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        agent = _DummyAgent()
        result = agent.execute(AgentContext(input_data={"required_field": "x"}))
        self.assertEqual(result.status, AgentStatus.SUCCESS)
        self.assertEqual(result.summary, "dummy ran")

    def test_execute_validation_failure_path(self):
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        agent = _DummyAgent()
        result = agent.execute(AgentContext(input_data={}))
        self.assertEqual(result.status, AgentStatus.FAILED)
        self.assertIn("required_field is missing", result.errors)

    def test_execute_never_raises_on_internal_exception(self):
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        agent = _CrashingAgent()
        result = agent.execute(AgentContext())  # must not raise
        self.assertEqual(result.status, AgentStatus.FAILED)
        self.assertIn("boom", result.errors[0])


class TestAgentRegistry(unittest.TestCase):
    def setUp(self):
        from agent_core.registry.agent_registry import AgentRegistry

        self.registry = AgentRegistry()  # a fresh instance, not the process singleton

    def test_register_and_get(self):
        from agent_core.base.base_agent import BaseAgent
        from agent_core.base.agent_result import AgentResult, AgentStatus

        class Foo(BaseAgent):
            agent_id = "foo"

            def run(self, context):
                return AgentResult(status=AgentStatus.SUCCESS, summary="foo")

        self.registry.register("foo", Foo)
        self.assertTrue(self.registry.is_available("foo"))
        self.assertIs(self.registry.get("foo"), Foo)
        self.assertEqual(self.registry.list_agents(), ["foo"])

    def test_duplicate_registration_raises(self):
        from agent_core.base.base_agent import BaseAgent
        from agent_core.base.agent_result import AgentResult, AgentStatus

        class Bar(BaseAgent):
            def run(self, context):
                return AgentResult(status=AgentStatus.SUCCESS, summary="bar")

        self.registry.register("bar", Bar)
        with self.assertRaises(ValueError):
            self.registry.register("bar", Bar)

    def test_permission_check(self):
        from agent_core.base.base_agent import BaseAgent
        from agent_core.base.agent_result import AgentResult, AgentStatus

        class Restricted(BaseAgent):
            def run(self, context):
                return AgentResult(status=AgentStatus.SUCCESS, summary="ok")

        self.registry.register("restricted", Restricted, allowed_roles=["md"])
        self.assertTrue(self.registry.is_permitted("restricted", "md"))
        self.assertFalse(self.registry.is_permitted("restricted", "desk1"))

    def test_permission_check_open_agent(self):
        from agent_core.base.base_agent import BaseAgent
        from agent_core.base.agent_result import AgentResult, AgentStatus

        class Open(BaseAgent):
            def run(self, context):
                return AgentResult(status=AgentStatus.SUCCESS, summary="ok")

        self.registry.register("open", Open)  # no allowed_roles = open to all
        self.assertTrue(self.registry.is_permitted("open", "desk4"))

    def test_process_wide_singleton_accessor(self):
        from agent_core.registry.agent_registry import get_registry

        self.assertIs(get_registry(), get_registry())


class TestAgentDispatcher(unittest.TestCase):
    def test_dispatch_one_unknown_agent(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.orchestration.agent_dispatcher import AgentDispatcher
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        registry = AgentRegistry()
        dispatcher = AgentDispatcher(registry)
        result = dispatcher.dispatch_one("nonexistent", AgentContext())
        self.assertEqual(result.status, AgentStatus.FAILED)

    def test_dispatch_one_success(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.orchestration.agent_dispatcher import AgentDispatcher
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentResult, AgentStatus
        from agent_core.base.base_agent import BaseAgent

        class Echo(BaseAgent):
            def run(self, context):
                return AgentResult(status=AgentStatus.SUCCESS, summary="echo", data={"q": context.get("q")})

        registry = AgentRegistry()
        registry.register("echo", Echo)
        dispatcher = AgentDispatcher(registry)
        result = dispatcher.dispatch_one("echo", AgentContext(input_data={"q": "hi"}))
        self.assertEqual(result.status, AgentStatus.SUCCESS)
        self.assertEqual(result.data["q"], "hi")

    def test_dispatch_one_permission_denied_is_skipped_not_failed(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.orchestration.agent_dispatcher import AgentDispatcher
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentResult, AgentStatus
        from agent_core.base.base_agent import BaseAgent

        class MdOnly(BaseAgent):
            def run(self, context):
                return AgentResult(status=AgentStatus.SUCCESS, summary="ok")

        registry = AgentRegistry()
        registry.register("md_only", MdOnly, allowed_roles=["md"])
        dispatcher = AgentDispatcher(registry)
        result = dispatcher.dispatch_one("md_only", AgentContext(user_role="desk1"))
        self.assertEqual(result.status, AgentStatus.SKIPPED)

    def test_dispatch_many(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.orchestration.agent_dispatcher import AgentDispatcher
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentResult, AgentStatus
        from agent_core.base.base_agent import BaseAgent

        class A(BaseAgent):
            def run(self, context):
                return AgentResult(status=AgentStatus.SUCCESS, summary="a")

        class B(BaseAgent):
            def run(self, context):
                return AgentResult(status=AgentStatus.SUCCESS, summary="b")

        registry = AgentRegistry()
        registry.register("a", A)
        registry.register("b", B)
        dispatcher = AgentDispatcher(registry)
        results = dispatcher.dispatch_many(["a", "b"], AgentContext())
        self.assertEqual(set(results.keys()), {"a", "b"})
        self.assertTrue(all(r.status == AgentStatus.SUCCESS for r in results.values()))


class TestOrchestratorInterface(unittest.TestCase):
    def test_handle_wires_the_three_steps_together(self):
        from agent_core.orchestration.orchestrator_interface import OrchestratorInterface
        from agent_core.base.agent_result import AgentResult, AgentStatus

        class FakeOrchestrator(OrchestratorInterface):
            def determine_agents(self, context):
                return ["a", "b"]

            def dispatch(self, agent_ids, context):
                return {
                    aid: AgentResult(status=AgentStatus.SUCCESS, summary=aid)
                    for aid in agent_ids
                }

            def combine_results(self, results):
                summaries = [r.summary for r in results.values()]
                return AgentResult(status=AgentStatus.SUCCESS, summary=" + ".join(summaries))

        from agent_core.base.agent_context import AgentContext

        orch = FakeOrchestrator()
        combined = orch.handle(AgentContext())
        self.assertEqual(combined.summary, "a + b")


class TestAutomationEvent(unittest.TestCase):
    def test_valid_event(self):
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.trigger_types import TriggerType

        event = AutomationEvent(
            event_type=TriggerType.THRESHOLD_TRIGGER,
            source="sales_monitor",
            payload={"metric": "revenue", "drop_pct": 22},
        )
        self.assertEqual(event.validate(), [])
        self.assertTrue(event.is_valid())
        self.assertTrue(event.event_id)

    def test_invalid_event_type(self):
        from agent_core.automation.automation_event import AutomationEvent

        event = AutomationEvent(event_type="not_a_trigger_type", source="x")  # type: ignore[arg-type]
        errors = event.validate()
        self.assertTrue(any("event_type" in e for e in errors))

    def test_missing_source(self):
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.trigger_types import TriggerType

        event = AutomationEvent(event_type=TriggerType.MANUAL_TRIGGER, source="")
        errors = event.validate()
        self.assertTrue(any("source" in e for e in errors))

    def test_invalid_priority_and_status(self):
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.trigger_types import TriggerType

        event = AutomationEvent(
            event_type=TriggerType.EVENT_TRIGGER,
            source="x",
            priority="urgent-ish",
            status="done",
        )
        errors = event.validate()
        self.assertTrue(any("priority" in e for e in errors))
        self.assertTrue(any("status" in e for e in errors))


class TestApprovalTypes(unittest.TestCase):
    def test_low_risk_does_not_require_approval(self):
        from agent_core.approvals.approval_types import RiskCategory, requires_approval

        self.assertFalse(requires_approval(RiskCategory.LOW))

    def test_high_and_critical_require_approval(self):
        from agent_core.approvals.approval_types import RiskCategory, requires_approval

        self.assertTrue(requires_approval(RiskCategory.HIGH))
        self.assertTrue(requires_approval(RiskCategory.CRITICAL))

    def test_action_types_are_defined(self):
        from agent_core.approvals.approval_types import ActionType

        expected = {
            "analysis", "alert", "report", "task",
            "communication", "purchase", "payment", "data_modification",
        }
        actual = {a.value for a in ActionType}
        self.assertEqual(actual, expected)


class TestAgentActivityLog(unittest.TestCase):
    def test_to_dict_shape(self):
        from agent_core.logging.agent_activity_models import AgentActivityLog

        log = AgentActivityLog(
            agent_name="tally_agent",
            trigger="manual",
            action="answer Tally question",
            result="answered",
            status="success",
            tools_used=["get_sales_register"],
        )
        d = log.to_dict()
        self.assertEqual(d["agent_name"], "tally_agent")
        self.assertEqual(d["status"], "success")
        self.assertIn("get_sales_register", d["tools_used"])
        self.assertTrue(d["activity_id"])
        self.assertTrue(d["timestamp"])


class TestTallyAgentAdapter(unittest.TestCase):
    """Structural tests only — see module docstring at the top of this file
    and agent_core/adapters/tally_agent_adapter.py for why run() (which would
    require a live Anthropic API key and Tally connection) is not exercised
    here."""

    def test_metadata(self):
        from agent_core.adapters import TallyAgentAdapter

        adapter = TallyAgentAdapter()
        self.assertEqual(adapter.agent_id, "tally_agent")
        self.assertEqual(adapter.agent_name, "Tally AI Agent")
        self.assertTrue(adapter.description)

    def test_validate_input_rejects_missing_query(self):
        from agent_core.adapters import TallyAgentAdapter
        from agent_core.base.agent_context import AgentContext

        adapter = TallyAgentAdapter()
        errors = adapter.validate_input(AgentContext(input_data={}))
        self.assertTrue(errors)

    def test_validate_input_accepts_valid_query(self):
        from agent_core.adapters import TallyAgentAdapter
        from agent_core.base.agent_context import AgentContext

        adapter = TallyAgentAdapter()
        errors = adapter.validate_input(AgentContext(input_data={"query": "What is our outstanding?"}))
        self.assertEqual(errors, [])

    def test_validate_input_rejects_non_list_history(self):
        from agent_core.adapters import TallyAgentAdapter
        from agent_core.base.agent_context import AgentContext

        adapter = TallyAgentAdapter()
        errors = adapter.validate_input(
            AgentContext(input_data={"query": "hi", "history": "not-a-list"})
        )
        self.assertTrue(any("history" in e for e in errors))

    def test_execute_short_circuits_on_invalid_input_without_calling_tally(self):
        """execute() must run validate_input() BEFORE run() — so passing bad
        input never reaches the (lazy) tally_agent import/call at all."""
        from agent_core.adapters import TallyAgentAdapter
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentStatus

        adapter = TallyAgentAdapter()
        result = adapter.execute(AgentContext(input_data={}))  # missing query
        self.assertEqual(result.status, AgentStatus.FAILED)
        self.assertIn("query", result.errors[0])
        # If this line raised (ImportError, credential error, etc.), it would
        # mean run() was reached despite invalid input — it must not be.


class TestRegistryCanHoldTheTallyAdapter(unittest.TestCase):
    """Step 7 requirement: the registry should be able to register a real,
    existing, safely-adaptable agent — demonstrated here with TallyAgentAdapter."""

    def test_register_tally_adapter(self):
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.adapters import TallyAgentAdapter

        registry = AgentRegistry()
        registry.register("tally_agent", TallyAgentAdapter, allowed_roles=["md"])
        self.assertTrue(registry.is_available("tally_agent"))
        self.assertIs(registry.get("tally_agent"), TallyAgentAdapter)
        self.assertTrue(registry.is_permitted("tally_agent", "md"))
        self.assertFalse(registry.is_permitted("tally_agent", "desk2"))


if __name__ == "__main__":
    unittest.main()
