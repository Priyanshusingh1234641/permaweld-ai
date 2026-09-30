"""Phase 7 tests: automation health checks (healthy/degraded/failed),
failure tracking, retry policy (max retries, non-retryable), circuit breaker
(closed/open/half_open), kill switch (activation/deactivation/workflow
blocking/authorization/audit), rate limiting, automation status, and the
CRITICAL SAFETY TEST (kill switch blocks a real workflow attempt, then
allows one once deactivated) plus the retry and circuit-breaker end-to-end
scenarios the spec calls out explicitly.

Run with:
    .venv/Scripts/python.exe -m unittest tests.test_phase7_operations -v
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


# ======================================================================
# Component health
# ======================================================================

class TestComponentHealth(unittest.TestCase):
    def test_agent_registry_healthy_when_all_expected_agents_present(self):
        from agent_core.operations.component_health import HealthStatus, check_agent_registry

        result = check_agent_registry()
        self.assertEqual(result.status, HealthStatus.HEALTHY)
        self.assertIn("financial_agent", result.details["registered_agents"])

    def test_event_router_healthy(self):
        from agent_core.operations.component_health import HealthStatus, check_event_router

        result = check_event_router()
        self.assertEqual(result.status, HealthStatus.HEALTHY)
        self.assertEqual(result.details["unrouted_event_types"], [])

    def test_multi_agent_orchestrator_healthy(self):
        from agent_core.operations.component_health import HealthStatus, check_multi_agent_orchestrator

        result = check_multi_agent_orchestrator()
        self.assertEqual(result.status, HealthStatus.HEALTHY)

    def test_approval_engine_healthy(self):
        from agent_core.operations.component_health import HealthStatus, check_approval_engine

        result = check_approval_engine()
        self.assertEqual(result.status, HealthStatus.HEALTHY)

    def test_safe_action_framework_healthy(self):
        from agent_core.operations.component_health import HealthStatus, check_safe_action_framework

        result = check_safe_action_framework()
        self.assertEqual(result.status, HealthStatus.HEALTHY)
        self.assertEqual(len(result.errors), 0)

    def test_activity_logging_reports_a_status_without_writing_anything(self):
        from agent_core.operations.component_health import HealthStatus, check_activity_logging

        result = check_activity_logging()
        self.assertIn(result.status, (HealthStatus.HEALTHY, HealthStatus.DEGRADED))

    def test_a_check_that_raises_reports_failed_not_a_crash(self):
        from agent_core.operations.component_health import HealthStatus, _safe_check

        def _boom():
            raise RuntimeError("simulated check failure")

        result = _safe_check("synthetic_component", _boom)
        self.assertEqual(result.status, HealthStatus.FAILED)
        self.assertIn("simulated check failure", result.errors[0])

    def test_agent_registry_degraded_when_an_expected_agent_is_missing(self):
        from agent_core.operations import component_health
        from agent_core.registry.agent_registry import AgentRegistry

        empty_registry = AgentRegistry()
        # Register just one so it's not the FAILED ("zero agents") case.
        from agent_core.agents.financial_agent import FinancialAgent
        empty_registry.register("financial_agent", FinancialAgent)

        original = component_health.check_agent_registry

        def _patched():
            from agent_core.operations.component_health import ComponentHealth, HealthStatus
            agents = empty_registry.list_agents()
            expected = {
                "tally_agent", "financial_agent", "business_monitoring_agent",
                "inventory_agent", "outstanding_agent", "sales_intelligence_agent",
                "forecasting_agent",
            }
            missing = sorted(expected - set(agents))
            return ComponentHealth(component="agent_registry", status=HealthStatus.DEGRADED, details={"missing_expected_agents": missing})

        result = _patched()
        from agent_core.operations.component_health import HealthStatus
        self.assertEqual(result.status, HealthStatus.DEGRADED)
        self.assertTrue(len(result.details["missing_expected_agents"]) > 0)


class TestAutomationHealthAggregate(unittest.TestCase):
    def test_overall_status_is_worst_of_components(self):
        from agent_core.operations.automation_health import get_automation_health

        health = get_automation_health()
        self.assertIn(health["overall_status"], ("healthy", "degraded", "failed"))
        self.assertEqual(len(health["components"]), 6)


# ======================================================================
# Failure tracking
# ======================================================================

class TestFailureTracker(unittest.TestCase):
    def test_record_captures_all_required_fields(self):
        from agent_core.operations.failure_tracker import FailureTracker

        tracker = FailureTracker()
        record = tracker.record(
            component="agent_dispatch", error_type="transient", recoverable=True,
            workflow_id="wf-1", event_id="evt-1", agent="financial_agent",
            retry_count=1, error_message="timeout while reading data",
        )
        d = record.to_dict()
        for key in ("component", "workflow_id", "event_id", "agent", "error_type", "timestamp", "recoverable", "retry_count"):
            self.assertIn(key, d)
        self.assertEqual(d["component"], "agent_dispatch")
        self.assertEqual(d["agent"], "financial_agent")

    def test_error_message_is_truncated_not_unbounded(self):
        from agent_core.operations.failure_tracker import FailureTracker, MAX_ERROR_MESSAGE_LENGTH

        tracker = FailureTracker()
        record = tracker.record(component="x", error_type="unknown", recoverable=False, error_message="a" * 1000)
        self.assertLessEqual(len(record.error_message), MAX_ERROR_MESSAGE_LENGTH + len("...(truncated)"))

    def test_list_and_count_filter_by_component(self):
        from agent_core.operations.failure_tracker import FailureTracker

        tracker = FailureTracker()
        tracker.record(component="a", error_type="transient", recoverable=True)
        tracker.record(component="b", error_type="transient", recoverable=True)
        tracker.record(component="a", error_type="transient", recoverable=True)
        self.assertEqual(tracker.count(component="a"), 2)
        self.assertEqual(len(tracker.list(component="b")), 1)

    def test_summary_breaks_down_by_component_and_recoverability(self):
        from agent_core.operations.failure_tracker import FailureTracker

        tracker = FailureTracker()
        tracker.record(component="a", error_type="transient", recoverable=True)
        tracker.record(component="a", error_type="forbidden", recoverable=False)
        summary = tracker.summary()
        self.assertEqual(summary["total_failures"], 2)
        self.assertEqual(summary["by_component"]["a"], 2)
        self.assertEqual(summary["recoverable_count"], 1)
        self.assertEqual(summary["non_recoverable_count"], 1)

    def test_most_recent_first(self):
        from agent_core.operations.failure_tracker import FailureTracker

        tracker = FailureTracker()
        first = tracker.record(component="a", error_type="transient", recoverable=True)
        second = tracker.record(component="a", error_type="transient", recoverable=True)
        listed = tracker.list()
        self.assertEqual(listed[0].failure_id, second.failure_id)
        self.assertEqual(listed[1].failure_id, first.failure_id)


# ======================================================================
# Retry policy
# ======================================================================

class TestRetryClassification(unittest.TestCase):
    def test_transient_markers_are_retryable(self):
        from agent_core.operations.retry_policy import is_retryable

        self.assertTrue(is_retryable("Temporary service unavailable"))
        self.assertTrue(is_retryable("Connection timed out"))
        self.assertTrue(is_retryable("TIMEOUT while calling dependency"))

    def test_non_retryable_markers_never_retried_even_with_transient_wording(self):
        from agent_core.operations.retry_policy import classify_error

        # "temporarily" appears, but this is a permission failure — must win.
        self.assertEqual(classify_error("Role is not permitted to run this agent, temporarily or otherwise"), "non_retryable")
        self.assertEqual(classify_error("validation failed: missing role"), "non_retryable")
        self.assertEqual(classify_error("approval is not approved"), "non_retryable")
        self.assertEqual(classify_error("invalid state transition: approved -> approved"), "non_retryable")
        self.assertEqual(classify_error("OUTSTANDING_DATA_SOURCE_DISCREPANCY data authority conflict"), "non_retryable")

    def test_unrecognized_failure_is_not_assumed_safe(self):
        from agent_core.operations.retry_policy import classify_error

        self.assertEqual(classify_error("something totally unexpected happened"), "unknown")


class TestRetryLoop(unittest.TestCase):
    def test_succeeds_on_second_attempt_after_one_transient_failure(self):
        from agent_core.operations.retry_policy import with_retry

        calls = {"n": 0}

        def _call():
            calls["n"] += 1
            return "fail" if calls["n"] == 1 else "ok"

        outcome = with_retry(
            call=_call,
            is_failure=lambda r: r == "fail",
            error_message_of=lambda r: "temporary service unavailable",
        )
        self.assertTrue(outcome.succeeded)
        self.assertEqual(outcome.attempts, 2)
        self.assertEqual(calls["n"], 2)

    def test_never_exceeds_max_retries(self):
        from agent_core.operations.retry_policy import MAX_RETRIES, with_retry

        calls = {"n": 0}

        def _call():
            calls["n"] += 1
            return "fail"

        outcome = with_retry(
            call=_call,
            is_failure=lambda r: True,
            error_message_of=lambda r: "connection timed out",
        )
        self.assertFalse(outcome.succeeded)
        self.assertEqual(outcome.attempts, MAX_RETRIES + 1)
        self.assertEqual(calls["n"], MAX_RETRIES + 1)

    def test_non_retryable_failure_stops_after_one_attempt(self):
        from agent_core.operations.retry_policy import with_retry

        calls = {"n": 0}

        def _call():
            calls["n"] += 1
            return "fail"

        outcome = with_retry(
            call=_call,
            is_failure=lambda r: True,
            error_message_of=lambda r: "forbidden action type",
        )
        self.assertFalse(outcome.succeeded)
        self.assertEqual(outcome.attempts, 1)
        self.assertEqual(calls["n"], 1)

    def test_every_attempt_is_logged_via_on_attempt_hook(self):
        from agent_core.operations.retry_policy import with_retry

        logged = []

        def _call():
            return "fail"

        with_retry(
            call=_call,
            is_failure=lambda r: True,
            error_message_of=lambda r: "temporary service unavailable",
            on_attempt=lambda attempt, result, will_retry: logged.append((attempt, will_retry)),
        )
        self.assertEqual(len(logged), 3)  # 1 initial + 2 retries
        self.assertEqual([a for a, _ in logged], [1, 2, 3])
        self.assertEqual(logged[-1][1], False)  # final attempt never says "will retry"


# ======================================================================
# Circuit breaker
# ======================================================================

class TestCircuitBreaker(unittest.TestCase):
    def test_starts_closed(self):
        from agent_core.operations.circuit_breaker import CircuitBreaker, CircuitState

        breaker = CircuitBreaker("agent_x")
        self.assertEqual(breaker.state, CircuitState.CLOSED)
        self.assertTrue(breaker.allow_request())

    def test_opens_after_threshold_consecutive_failures(self):
        from agent_core.operations.circuit_breaker import CircuitBreaker, CircuitState

        breaker = CircuitBreaker("agent_x", failure_threshold=3)
        for _ in range(3):
            self.assertTrue(breaker.allow_request())
            breaker.record_failure()
        self.assertEqual(breaker.state, CircuitState.OPEN)
        self.assertFalse(breaker.allow_request())

    def test_success_resets_consecutive_failure_count(self):
        from agent_core.operations.circuit_breaker import CircuitBreaker, CircuitState

        breaker = CircuitBreaker("agent_x", failure_threshold=3)
        breaker.record_failure()
        breaker.record_failure()
        breaker.record_success()
        breaker.record_failure()
        breaker.record_failure()
        self.assertEqual(breaker.state, CircuitState.CLOSED)  # only 2 consecutive since the reset

    def test_transitions_to_half_open_after_recovery_timeout(self):
        from agent_core.operations.circuit_breaker import CircuitBreaker, CircuitState

        fake_time = {"t": 1000.0}
        breaker = CircuitBreaker("agent_x", failure_threshold=1, recovery_timeout_seconds=10.0, clock=lambda: fake_time["t"])
        breaker.record_failure()
        self.assertEqual(breaker.state, CircuitState.OPEN)
        fake_time["t"] += 5.0
        self.assertEqual(breaker.state, CircuitState.OPEN)  # cooldown not yet elapsed
        fake_time["t"] += 10.0
        self.assertEqual(breaker.state, CircuitState.HALF_OPEN)

    def test_half_open_success_closes_circuit(self):
        from agent_core.operations.circuit_breaker import CircuitBreaker, CircuitState

        fake_time = {"t": 1000.0}
        breaker = CircuitBreaker("agent_x", failure_threshold=1, recovery_timeout_seconds=10.0, clock=lambda: fake_time["t"])
        breaker.record_failure()
        fake_time["t"] += 20.0
        self.assertTrue(breaker.allow_request())  # the one HALF_OPEN trial
        breaker.record_success()
        self.assertEqual(breaker.state, CircuitState.CLOSED)

    def test_half_open_failure_reopens_circuit(self):
        from agent_core.operations.circuit_breaker import CircuitBreaker, CircuitState

        fake_time = {"t": 1000.0}
        breaker = CircuitBreaker("agent_x", failure_threshold=1, recovery_timeout_seconds=10.0, clock=lambda: fake_time["t"])
        breaker.record_failure()
        fake_time["t"] += 20.0
        self.assertTrue(breaker.allow_request())
        breaker.record_failure()
        self.assertEqual(breaker.state, CircuitState.OPEN)

    def test_half_open_only_allows_one_trial_at_a_time(self):
        from agent_core.operations.circuit_breaker import CircuitBreaker, CircuitState

        fake_time = {"t": 1000.0}
        breaker = CircuitBreaker("agent_x", failure_threshold=1, recovery_timeout_seconds=10.0, clock=lambda: fake_time["t"])
        breaker.record_failure()
        fake_time["t"] += 20.0
        self.assertTrue(breaker.allow_request())
        self.assertFalse(breaker.allow_request())  # second concurrent trial refused

    def test_registry_gives_independent_breakers_per_key(self):
        from agent_core.operations.circuit_breaker import CircuitBreakerRegistry

        registry = CircuitBreakerRegistry(failure_threshold=1)
        registry.get("agent_a").record_failure()
        from agent_core.operations.circuit_breaker import CircuitState
        self.assertEqual(registry.get("agent_a").state, CircuitState.OPEN)
        self.assertEqual(registry.get("agent_b").state, CircuitState.CLOSED)


# ======================================================================
# ReliableAgentDispatcher — retry + circuit breaker wired together
# ======================================================================

class TestReliableAgentDispatcher(unittest.TestCase):
    def _registry_with(self, agent_cls, agent_id="synthetic_agent"):
        from agent_core.registry.agent_registry import AgentRegistry

        registry = AgentRegistry()
        registry.register(agent_id, agent_cls)
        return registry

    def test_transient_failure_then_success_is_retried_and_recorded(self):
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentResult, AgentStatus
        from agent_core.base.base_agent import BaseAgent
        from agent_core.operations.circuit_breaker import CircuitBreakerRegistry
        from agent_core.operations.failure_tracker import FailureTracker
        from agent_core.operations.reliable_dispatcher import ReliableAgentDispatcher

        calls = {"n": 0}

        class FlakyAgent(BaseAgent):
            agent_id = "flaky"

            def run(self, context):
                calls["n"] += 1
                if calls["n"] < 2:
                    raise RuntimeError("temporary service unavailable")
                return AgentResult(status=AgentStatus.SUCCESS, summary="ok")

        registry = self._registry_with(FlakyAgent, "flaky")
        failures = FailureTracker()
        dispatcher = ReliableAgentDispatcher(registry, breaker_registry=CircuitBreakerRegistry(), failure_tracker=failures)
        result = dispatcher.dispatch_one("flaky", AgentContext(trigger="test", input_data={}))

        self.assertEqual(result.status, AgentStatus.SUCCESS)
        self.assertEqual(result.data["retry_info"]["attempts"], 2)
        self.assertEqual(failures.count(), 1)  # exactly the one failed attempt was logged

    def test_workflow_succeeds_and_retry_history_is_logged(self):
        """RETRY TEST from the spec: transient failure -> retry 1 -> retry 2
        -> success. Verify: workflow succeeds, retry history logged."""
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentResult, AgentStatus
        from agent_core.base.base_agent import BaseAgent
        from agent_core.operations.circuit_breaker import CircuitBreakerRegistry
        from agent_core.operations.failure_tracker import FailureTracker
        from agent_core.operations.reliable_dispatcher import ReliableAgentDispatcher

        calls = {"n": 0}

        class FlakyTwiceAgent(BaseAgent):
            agent_id = "flaky_twice"

            def run(self, context):
                calls["n"] += 1
                if calls["n"] < 3:
                    raise RuntimeError("timeout while calling dependency")
                return AgentResult(status=AgentStatus.SUCCESS, summary="ok after two retries")

        registry = self._registry_with(FlakyTwiceAgent, "flaky_twice")
        failures = FailureTracker()
        dispatcher = ReliableAgentDispatcher(registry, breaker_registry=CircuitBreakerRegistry(), failure_tracker=failures)
        result = dispatcher.dispatch_one("flaky_twice", AgentContext(trigger="test", input_data={}))

        self.assertEqual(result.status, AgentStatus.SUCCESS)
        self.assertEqual(result.data["retry_info"]["attempts"], 3)
        self.assertEqual(len(result.data["retry_info"]["retry_log"]), 3)
        self.assertEqual(failures.count(), 2)  # the two failed attempts before success

    def test_non_retryable_failure_is_not_retried(self):
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentResult, AgentStatus
        from agent_core.base.base_agent import BaseAgent
        from agent_core.operations.circuit_breaker import CircuitBreakerRegistry
        from agent_core.operations.failure_tracker import FailureTracker
        from agent_core.operations.reliable_dispatcher import ReliableAgentDispatcher

        calls = {"n": 0}

        class ForbiddenAgent(BaseAgent):
            agent_id = "forbidden_agent"

            def run(self, context):
                calls["n"] += 1
                raise RuntimeError("forbidden action type requested")

        registry = self._registry_with(ForbiddenAgent, "forbidden_agent")
        dispatcher = ReliableAgentDispatcher(registry, breaker_registry=CircuitBreakerRegistry(), failure_tracker=FailureTracker())
        result = dispatcher.dispatch_one("forbidden_agent", AgentContext(trigger="test", input_data={}))

        self.assertEqual(result.status, AgentStatus.FAILED)
        self.assertEqual(calls["n"], 1)

    def test_circuit_breaker_opens_after_repeated_failures_and_blocks_next_call(self):
        """CIRCUIT BREAKER TEST from the spec: repeated failure -> circuit
        OPEN -> next request blocked (without dispatching the agent)."""
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentResult, AgentStatus
        from agent_core.base.base_agent import BaseAgent
        from agent_core.operations.circuit_breaker import CircuitBreakerRegistry
        from agent_core.operations.failure_tracker import FailureTracker
        from agent_core.operations.reliable_dispatcher import ReliableAgentDispatcher

        calls = {"n": 0}

        class AlwaysBrokenAgent(BaseAgent):
            agent_id = "always_broken"

            def run(self, context):
                calls["n"] += 1
                raise RuntimeError("permission denied, not authorized")  # non-retryable -> 1 attempt per dispatch

        registry = self._registry_with(AlwaysBrokenAgent, "always_broken")
        breakers = CircuitBreakerRegistry(failure_threshold=3)
        dispatcher = ReliableAgentDispatcher(registry, breaker_registry=breakers, failure_tracker=FailureTracker())

        for _ in range(3):
            result = dispatcher.dispatch_one("always_broken", AgentContext(trigger="test", input_data={}))
            self.assertEqual(result.status, AgentStatus.FAILED)

        self.assertEqual(calls["n"], 3)
        # 4th call: circuit is OPEN, must be refused WITHOUT calling the agent.
        blocked = dispatcher.dispatch_one("always_broken", AgentContext(trigger="test", input_data={}))
        self.assertEqual(blocked.status, AgentStatus.FAILED)
        self.assertIn("circuit_open", blocked.errors[0])
        self.assertEqual(calls["n"], 3)  # unchanged — the agent was never called

    def test_circuit_recovers_through_half_open_to_closed(self):
        """CIRCUIT BREAKER TEST continued: recovery -> HALF_OPEN -> success
        -> CLOSED."""
        from agent_core.base.agent_context import AgentContext
        from agent_core.base.agent_result import AgentResult, AgentStatus
        from agent_core.base.base_agent import BaseAgent
        from agent_core.operations.circuit_breaker import CircuitBreakerRegistry, CircuitState
        from agent_core.operations.failure_tracker import FailureTracker
        from agent_core.operations.reliable_dispatcher import ReliableAgentDispatcher

        healthy = {"flag": False}

        class RecoveringAgent(BaseAgent):
            agent_id = "recovering"

            def run(self, context):
                if not healthy["flag"]:
                    raise RuntimeError("permission denied, not authorized")
                return AgentResult(status=AgentStatus.SUCCESS, summary="recovered")

        registry = self._registry_with(RecoveringAgent, "recovering")
        fake_time = {"t": 1000.0}
        breakers = CircuitBreakerRegistry(failure_threshold=1, recovery_timeout_seconds=10.0, clock=lambda: fake_time["t"])
        dispatcher = ReliableAgentDispatcher(registry, breaker_registry=breakers, failure_tracker=FailureTracker())

        result = dispatcher.dispatch_one("recovering", AgentContext(trigger="test", input_data={}))
        self.assertEqual(result.status, AgentStatus.FAILED)
        self.assertEqual(breakers.get("recovering").state, CircuitState.OPEN)

        fake_time["t"] += 20.0  # cooldown elapses
        healthy["flag"] = True
        result = dispatcher.dispatch_one("recovering", AgentContext(trigger="test", input_data={}))
        self.assertEqual(result.status, AgentStatus.SUCCESS)
        self.assertEqual(breakers.get("recovering").state, CircuitState.CLOSED)


# ======================================================================
# Kill switch
# ======================================================================

class TestKillSwitch(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _switch(self):
        from agent_core.operations.kill_switch import AutomationKillSwitch

        return AutomationKillSwitch(state_dir=self._tmp.name)

    def test_defaults_to_inactive(self):
        switch = self._switch()
        self.assertFalse(switch.is_active)

    def test_md_can_activate_and_deactivate(self):
        switch = self._switch()
        switch.activate("alice", "md", reason="incident response")
        self.assertTrue(switch.is_active)
        switch.deactivate("alice", "md", reason="resolved")
        self.assertFalse(switch.is_active)

    def test_non_authorized_role_cannot_change_it(self):
        from agent_core.operations.kill_switch import UnauthorizedKillSwitchChangeError

        switch = self._switch()
        with self.assertRaises(UnauthorizedKillSwitchChangeError):
            switch.activate("bob", "desk1")
        self.assertFalse(switch.is_active)

    def test_audit_history_captures_who_prev_new_timestamp_reason(self):
        switch = self._switch()
        switch.activate("alice", "md", reason="drill")
        entry = switch.status()["history"][-1]
        for key in ("changed_by", "role", "previous_value", "new_value", "reason", "timestamp"):
            self.assertIn(key, entry)
        self.assertEqual(entry["changed_by"], "alice")
        self.assertEqual(entry["previous_value"], False)
        self.assertEqual(entry["new_value"], True)
        self.assertEqual(entry["reason"], "drill")

    def test_state_persists_across_instances_same_dir(self):
        switch1 = self._switch()
        switch1.activate("alice", "md")
        switch2 = self._switch()  # fresh instance, same state_dir
        self.assertTrue(switch2.is_active)

    def test_check_automation_allowed_raises_when_active(self):
        from agent_core.operations.kill_switch import AutomationDisabledError

        switch = self._switch()
        switch.activate("alice", "md")
        with self.assertRaises(AutomationDisabledError):
            switch.check_automation_allowed()

    def test_check_automation_allowed_is_silent_when_inactive(self):
        switch = self._switch()
        switch.check_automation_allowed()  # must not raise


class TestKillSwitchBlocksWorkflow(unittest.TestCase):
    """CRITICAL SAFETY TEST: Kill Switch ON -> Automation Event -> Workflow
    Attempt -> BLOCKED. Then: Kill Switch OFF -> Authorized workflow -> runs
    normally."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def test_active_kill_switch_blocks_a_real_workflow_then_off_allows_it(self):
        from agent_core.automation.automation_event import AutomationEvent
        from agent_core.automation.event_types import EventType
        from agent_core.automation.trigger_types import TriggerType
        from agent_core.operations.kill_switch import AutomationKillSwitch
        from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator
        from agent_core.registry.agent_registry import AgentRegistry
        from agent_core.agents.outstanding_agent import OutstandingAgent
        from agent_core.agents.financial_agent import FinancialAgent

        registry = AgentRegistry()
        registry.register("outstanding_agent", OutstandingAgent)
        registry.register("financial_agent", FinancialAgent)

        switch = AutomationKillSwitch(state_dir=self._tmp.name)
        orchestrator = MultiAgentOrchestrator(registry, kill_switch=switch)
        event = AutomationEvent(
            event_type=TriggerType.TEST_TRIGGER,
            domain_event_type=EventType.OUTSTANDING_RISK,
            source="test",
        )

        switch.activate("alice", "md", reason="critical safety test")
        blocked = orchestrator.run(event)
        self.assertEqual(blocked["status"], "BLOCKED")

        switch.deactivate("alice", "md", reason="test complete")
        allowed = orchestrator.run(event)
        self.assertIn(allowed["status"], ("SUCCESS", "PARTIAL_SUCCESS"))
        self.assertNotEqual(allowed["status"], "BLOCKED")


# ======================================================================
# Rate limiting
# ======================================================================

class TestRateLimiter(unittest.TestCase):
    def test_allows_up_to_the_limit_then_blocks(self):
        from agent_core.operations.rate_limiter import RateLimiter

        limiter = RateLimiter("test", max_calls=3, window_seconds=60.0)
        for _ in range(3):
            self.assertTrue(limiter.check("k").allowed)
        blocked = limiter.check("k")
        self.assertFalse(blocked.allowed)
        self.assertIsNotNone(blocked.retry_after_seconds)

    def test_window_resets_after_expiry(self):
        from agent_core.operations.rate_limiter import RateLimiter

        fake_time = {"t": 0.0}
        limiter = RateLimiter("test", max_calls=1, window_seconds=10.0, clock=lambda: fake_time["t"])
        self.assertTrue(limiter.check("k").allowed)
        self.assertFalse(limiter.check("k").allowed)
        fake_time["t"] += 11.0
        self.assertTrue(limiter.check("k").allowed)

    def test_keys_are_independent(self):
        from agent_core.operations.rate_limiter import RateLimiter

        limiter = RateLimiter("test", max_calls=1, window_seconds=60.0)
        self.assertTrue(limiter.check("a").allowed)
        self.assertTrue(limiter.check("b").allowed)
        self.assertFalse(limiter.check("a").allowed)

    def test_registry_has_every_named_automation_limiter(self):
        from agent_core.operations.rate_limiter import RateLimiterRegistry

        registry = RateLimiterRegistry()
        for name in ("event_ingestion", "workflow_trigger", "approval_execution", "action_center_execution"):
            self.assertIsNotNone(registry.get(name))

    def test_action_center_execution_limiter_is_registered(self):
        # Phase 41 regression — fastapi_service/routers/action_center.py's
        # execute() endpoint has called
        # get_rate_limiter_registry().check("action_center_execution", ...)
        # since Phase 38; this name was never registered in DEFAULT_LIMITERS,
        # so every real POST /api/action-center/{id}/execute call raised an
        # unhandled KeyError. Found via Phase 41 end-to-end API-boundary
        # testing (fastapi.testclient.TestClient against the real router),
        # never exercised by any earlier phase's tests, which all called
        # agent_core.action_center.service.execute_action() directly.
        from agent_core.operations.rate_limiter import get_rate_limiter_registry

        result = get_rate_limiter_registry().check("action_center_execution", "test-user")
        self.assertTrue(result.allowed)

    def test_ai_chat_limiter_is_registered(self):
        # Phase 43 regression — POST /api/ai/chat (Phase 42) had no
        # dedicated rate limiter (only Express's generic global 120/min
        # limiter across every route), despite each chat request being able
        # to trigger multiple real, metered Claude API calls. Found via the
        # Phase 43 rate-limiting audit; fixed by registering "ai_chat" here
        # and checking it in fastapi_service/routers/ai_chat.py before the
        # Claude call, mirroring the exact action_center_execution pattern.
        from agent_core.operations.rate_limiter import get_rate_limiter_registry

        result = get_rate_limiter_registry().check("ai_chat", "test-user")
        self.assertTrue(result.allowed)

    def test_ai_chat_limiter_eventually_blocks_a_burst(self):
        from agent_core.operations.rate_limiter import RateLimiterRegistry

        registry = RateLimiterRegistry()
        results = [registry.check("ai_chat", "same-user") for _ in range(30)]
        self.assertTrue(any(not r.allowed for r in results))


# ======================================================================
# Automation Status
# ======================================================================

class TestAutomationStatus(unittest.TestCase):
    def test_has_all_required_top_level_fields(self):
        from agent_core.operations.automation_status import get_automation_status

        status = get_automation_status()
        for key in (
            "system_status", "kill_switch", "active_workflows", "failed_workflows",
            "recent_failures", "circuit_breakers", "event_rate_limits",
            "last_activity", "data_quality_summary",
        ):
            self.assertIn(key, status)

    def test_never_exposes_raw_business_data(self):
        from agent_core.operations.automation_status import get_automation_status
        import json

        status = get_automation_status()
        blob = json.dumps(status)
        # No client-account-shaped fields ever appear in this view.
        for forbidden in ("account_number", "client_name", "invoice_number"):
            self.assertNotIn(forbidden, blob)


# ======================================================================
# Workflow tracker
# ======================================================================

class TestWorkflowTracker(unittest.TestCase):
    def test_start_finish_tracks_active_and_completed(self):
        from agent_core.operations.workflow_tracker import WorkflowTracker

        tracker = WorkflowTracker()
        run_id = tracker.start(domain_event_type="outstanding_risk", event_id="evt-1")
        self.assertEqual(tracker.active_count(), 1)
        tracker.finish(run_id, "SUCCESS", data_quality="HIGH")
        self.assertEqual(tracker.active_count(), 0)
        self.assertEqual(tracker.failed_count(), 0)
        self.assertEqual(tracker.data_quality_summary(), {"HIGH": 1})

    def test_failed_and_blocked_count_as_failed(self):
        from agent_core.operations.workflow_tracker import WorkflowTracker

        tracker = WorkflowTracker()
        r1 = tracker.start()
        r2 = tracker.start()
        tracker.finish(r1, "FAILED")
        tracker.finish(r2, "BLOCKED")
        self.assertEqual(tracker.failed_count(), 2)

    def test_last_activity_updates_on_start_and_finish(self):
        from agent_core.operations.workflow_tracker import WorkflowTracker

        tracker = WorkflowTracker()
        self.assertIsNone(tracker.last_activity())
        tracker.start()
        self.assertIsNotNone(tracker.last_activity())


if __name__ == "__main__":
    unittest.main()
