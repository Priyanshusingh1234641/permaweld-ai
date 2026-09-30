# Multi-Agent Workflow Report — Phase 5

## Architecture

```
AutomationEvent (validated)
        |
  Trigger-safety check (SAFE_TRIGGER_TYPES only, unless explicitly overridden)
        |
  resolve_workflow(domain_event_type, payload)  <- event_router.py, deterministic
        |
  Sequential dispatch via AgentDispatcher.dispatch_one() per agent_id
  (same dispatcher every prior-phase agent already uses)
        |
  Collect AgentResult per agent — never abort on one agent's failure
        |
  combine_insights(agent_results)  <- insight_combiner.py
        |
  overall_risk = max(risk_level across non-SKIPPED results)
        |
  Optionally build ApprovalCandidate (never auto-approved)
        |
  Return a single workflow-result dict (status, agent_results, insight,
  overall_risk, approval_candidate, warnings, ...)
```

Implemented in `agent_core/orchestration/multi_agent_orchestrator.py`
(`MultiAgentOrchestrator.run()`). This is a distinct class from
`agents/orchestrator.py::MasterOrchestrator` (Command Center) — the two do
not call each other; see `AUTOMATION_ARCHITECTURE_AUDIT.md`.

## Failure handling

- **One agent fails, others succeed** → `status = "PARTIAL_SUCCESS"`. The
  failing agent's error message is preserved verbatim in `warnings` (never
  hidden or swallowed) and the agent_id is listed in `failed_agents`.
  Verified live in `TestMultiAgentOrchestratorFailureHandling::test_partial_failure_does_not_abort_workflow`.
- **All agents fail** → `status = "FAILED"`, no insight/candidate is
  produced (there is nothing successful to base one on). Verified by
  `test_all_agents_failing_reports_failed_not_partial`.
- **An agent is SKIPPED** (e.g. missing data) → tracked separately in
  `unavailable_data`, does not count as a hard failure but does prevent a
  clean `SUCCESS` status (falls to `PARTIAL_SUCCESS`).
- **Invalid event** (fails `event.validate()`) → `status = "FAILED"` before
  any agent is dispatched — a bad event never reaches the dispatcher.
- **Unsafe trigger type** (anything outside `MANUAL_TRIGGER`,
  `TEST_TRIGGER`, `SCHEDULED_TEST_TRIGGER`) → raises
  `WorkflowTriggerNotAllowedError` rather than silently running; the caller
  must explicitly pass `allow_unsafe_trigger=True`, which nothing in this
  codebase does.

Errors are never hidden: every failure's original exception message is
threaded through into `warnings`, confirmed by
`test_errors_are_never_hidden`.

## Live-verified workflows (this session, against real data)

### `OUTSTANDING_RISK` → `outstanding_agent`, `financial_agent`
```
status: SUCCESS
overall_risk: critical
authoritative_outstanding_total: 17534732.53   (matches Phase 2.5-fixed figure)
data_quality: MEDIUM (financial_agent.period_comparison is the stale component)
approval_candidate: created, requires_human_review=true, status=pending_review
```

### Explicit multi-agent workflow → `sales_intelligence_agent`,
`inventory_agent` (with `modes: ["EXCESS_STOCK"]`), `outstanding_agent`,
`forecasting_agent`
```
status: SUCCESS, all 4 agents succeeded
overall_risk: critical
correlated_findings:
  - possible_excess_inventory_risk (sales declining + 6 excess-stock products)
  - liquidity_risk (outstanding risk elevated + sales declining)
warnings:
  - OUTSTANDING_DATA_SOURCE_DISCREPANCY (see INSIGHT_ENGINE_RULES.md)
authoritative_outstanding_total: 17534732.53
```

Both runs were made through the real, auth-gated path:
`POST /api/agent-core-test/workflow/test` (Express, `requireRole("md")`) →
`POST /agent-core-test/workflow/test` (FastAPI) → `MultiAgentOrchestrator.run()`.

## Agents used per workflow (summary)

| Workflow | Agents |
|---|---|
| SALES_DROP | sales_intelligence_agent, forecasting_agent, financial_agent |
| LOW_STOCK / EXCESS_STOCK / INVENTORY_RISK | inventory_agent, forecasting_agent |
| OUTSTANDING_RISK | outstanding_agent, financial_agent |
| FINANCIAL_ANOMALY | financial_agent, outstanding_agent |
| FORECAST_RISK | forecasting_agent, financial_agent |

No workflow in this phase writes anywhere, sends any message, or executes
any action — every agent dispatched by `MultiAgentOrchestrator` is one of
the six confirmed read-only Phase 2–4 agents plus the read-only Tally
adapter, and `MultiAgentOrchestrator`'s own code contains no write,
messaging, or Tally-mutation calls (verified by
`test_never_returns_a_write_action`, which asserts every agent result's
`actions` list is empty and `requires_approval` is false at the individual
agent level — the *workflow*-level approval decision is a separate,
always-`requires_human_review=True` `ApprovalCandidate`).
