"""ReliableAgentDispatcher — Phase 7 Parts 5 & 6, wired together.

Drop-in replacement for agent_core/orchestration/agent_dispatcher.py's
AgentDispatcher: same public interface (`dispatch_one`, `dispatch_many`),
same return type (AgentResult), so MultiAgentOrchestrator can use this
instead with no change to its own dispatch-result handling. It wraps —
never replaces — the existing AgentDispatcher: every actual agent
invocation still goes through AgentDispatcher.dispatch_one() (permission
check, instantiation, BaseAgent.execute()'s own try/except), unchanged.

Per agent_id:
    1. Circuit breaker check (circuit_breaker.py). OPEN -> immediate FAILED
       result, the agent is never called, no retry budget is spent.
    2. Retry loop (retry_policy.py). Only a transiently-classified failure
       (per retry_policy.classify_error) is retried, up to MAX_RETRIES (2).
       Every attempt — success or failure — that fails is logged to
       FailureTracker (failure_tracker.py) before the loop decides whether
       to retry, so "every retry must be logged" holds even if a later
       attempt succeeds.
    3. The dispatch's final outcome (after retries are exhausted or a retry
       succeeds) updates exactly one circuit-breaker success/failure count —
       retries are for transient blips within one dispatch; the breaker is
       for sustained failure across many dispatches.

Kill-switch enforcement is NOT here — it is checked once per workflow at
MultiAgentOrchestrator.run()'s entry point (see kill_switch.py and
multi_agent_orchestrator.py), not per agent, since "stop new automated
workflows" is a workflow-level concept, not a per-agent one.
"""
from __future__ import annotations

from agent_core.base.agent_context import AgentContext
from agent_core.base.agent_result import AgentResult, AgentStatus
from agent_core.operations.circuit_breaker import CircuitBreakerRegistry
from agent_core.operations.failure_tracker import FailureTracker
from agent_core.operations.retry_policy import MAX_RETRIES, RetryOutcome, classify_error, with_retry
from agent_core.orchestration.agent_dispatcher import AgentDispatcher
from agent_core.registry.agent_registry import AgentRegistry, get_registry


class ReliableAgentDispatcher:
    def __init__(
        self,
        registry: AgentRegistry | None = None,
        inner: AgentDispatcher | None = None,
        breaker_registry: CircuitBreakerRegistry | None = None,
        failure_tracker: FailureTracker | None = None,
        max_retries: int = MAX_RETRIES,
        workflow_id: str | None = None,
    ) -> None:
        self._registry = registry or get_registry()
        self._inner = inner or AgentDispatcher(self._registry)
        # Deliberately NOT the process-wide singletons by default (contrast
        # with every other Phase 7 module, which defaults to its own
        # singleton). MultiAgentOrchestrator constructs a fresh
        # ReliableAgentDispatcher per instance, and Phase 5/6's own test
        # suite constructs a fresh MultiAgentOrchestrator per test method
        # with synthetic always-failing agents — sharing one process-wide
        # circuit breaker registry across all of them would let failures in
        # one unrelated test trip a breaker that then silently blocks a
        # later test using the same agent_id. Production call sites that
        # want persistent, observable breaker/failure state (the real
        # /workflow/test endpoint, so Automation Status reflects it) pass
        # the singletons explicitly — see fastapi_service/routers/
        # agent_core_test.py.
        self._breakers = breaker_registry or CircuitBreakerRegistry()
        self._failures = failure_tracker or FailureTracker()
        self._max_retries = max_retries
        self._workflow_id = workflow_id  # attached to failure records for traceability

    def dispatch_one(self, agent_id: str, context: AgentContext) -> AgentResult:
        breaker = self._breakers.get(agent_id)

        if not breaker.allow_request():
            self._failures.record(
                component="agent_dispatch",
                error_type="circuit_open",
                recoverable=True,
                workflow_id=self._workflow_id,
                event_id=context.metadata.get("automation_event_id"),
                agent=agent_id,
                error_message=f"circuit breaker for {agent_id!r} is open — call refused without dispatching",
            )
            return AgentResult(
                status=AgentStatus.FAILED,
                summary=f"Agent '{agent_id}' temporarily disabled by circuit breaker (state=open)",
                errors=[f"circuit_open: {agent_id}"],
            )

        def _call() -> AgentResult:
            return self._inner.dispatch_one(agent_id, context)

        def _is_failure(result: AgentResult) -> bool:
            return result.status == AgentStatus.FAILED

        def _error_message_of(result: AgentResult) -> str:
            return "; ".join(result.errors) if result.errors else result.summary

        def _on_attempt(attempt: int, result: AgentResult, will_retry: bool) -> None:
            if not _is_failure(result):
                return
            message = _error_message_of(result)
            self._failures.record(
                component="agent_dispatch",
                error_type=classify_error(message),
                recoverable=will_retry,
                workflow_id=self._workflow_id,
                event_id=context.metadata.get("automation_event_id"),
                agent=agent_id,
                retry_count=attempt - 1,
                error_message=message,
            )

        outcome: RetryOutcome = with_retry(
            call=_call,
            is_failure=_is_failure,
            error_message_of=_error_message_of,
            max_retries=self._max_retries,
            on_attempt=_on_attempt,
        )

        if outcome.succeeded:
            breaker.record_success()
            result = outcome.result
            if outcome.attempts > 1:
                # Annotate — never mutate errors/status — so callers (and the
                # Automation Status view) can see a workflow that only
                # succeeded after a retry, without changing what "SUCCESS"
                # means to any existing Phase 5/6 consumer of this shape.
                result.data = dict(result.data)
                result.data["retry_info"] = {"attempts": outcome.attempts, "retry_log": outcome.retry_log}
            return result

        breaker.record_failure()
        result = outcome.result
        result.data = dict(result.data)
        result.data["retry_info"] = {"attempts": outcome.attempts, "retry_log": outcome.retry_log}
        return result

    def dispatch_many(self, agent_ids: list[str], context: AgentContext) -> dict[str, AgentResult]:
        return {agent_id: self.dispatch_one(agent_id, context) for agent_id in agent_ids}
