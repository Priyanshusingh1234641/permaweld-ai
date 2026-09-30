# AUTOMATION_ARCHITECTURE_AUDIT.md

Re-verified against current source this session (not assumed from prior phase docs).

## Live automation

**`server/src/services/scheduler.ts`** — the one genuinely live, production automation
system. `node-cron`, in-process, 3 jobs confirmed unchanged at lines 102-104:
`dailyAlertCheck` (9am daily), `eveningSummary` (6pm daily), `autoStockReport` (Mon 8am).
Calls `pyClient` → FastAPI → `POST /notifications/send-email`. **Untouched by Phase 5,
and will remain untouched** — Phase 5's event system is entirely separate and does not
hook into this scheduler.

**`agent_core/integrations/automation_trigger.py`** (built Phase 3) — the existing,
narrow automation integration point. `run_agent_from_event()` accepts an
`AutomationEvent` and dispatches exactly one registered agent through it.
`SAFE_TRIGGER_TYPES = {MANUAL_TRIGGER, TEST_TRIGGER}` — confirmed unchanged; anything
else raises `TriggerNotAllowedError` unless a caller explicitly passes
`allow_unsafe_trigger=True` (nothing in this codebase does). This is the direct
foundation Phase 5's event router builds on — not replaced, extended.

## Legacy / orphaned automation (unchanged since Phase 1-3, re-confirmed present)

- `run_daily_alerts.py`/`.bat`, `run_evening_summary.py`, `run_pdf_report.py` — superseded
  by `scheduler.ts` per that file's own comment.
- `alerts/alert_agent.py` — orphaned, no scheduler references it.
- `live_sync.py`'s `schedule`-package thread — orphaned, only starts from the legacy
  Streamlit dashboard's "Auto Sync ON" button.
- `setup_backup_scheduler.bat` — separate Windows Task Scheduler registration, never
  consolidated into `scheduler.ts`.

None of these are touched by Phase 5.

## `agents/orchestrator.py::MasterOrchestrator`

Confirmed unchanged: `run_all()` (makes a real Claude call + writes a report file),
`load_last_report()` (read-only, no Claude call — the one method
`ExistingOrchestratorAdapter` from Phase 2 safely reuses), `query()` (real Claude call).
**Not modified this phase.** Phase 5's `MultiAgentOrchestrator` is a **new, separate**
class — it does not replace, wrap more deeply, or call into `MasterOrchestrator` at all;
it only coordinates the `agent_core` agents (Financial, BusinessMonitoring, Inventory,
Outstanding, SalesIntelligence, Forecasting, Tally adapter), which is a fundamentally
different scope than `MasterOrchestrator`'s Command-Center-specific 5 sub-agents.

## Command Center

`fastapi_service/routers/command_center.py` — confirmed unchanged, still calls
`MasterOrchestrator` directly, entirely independent of anything Phase 5 builds.

## Which events can safely trigger Agent Core (Phase 5's actual new capability)

Nothing currently does, automatically. Phase 5 builds the event router/orchestrator as
new, additive infrastructure that is itself only reachable via `MANUAL_TRIGGER`,
`TEST_TRIGGER`, or a new `SCHEDULED_TEST_TRIGGER` (Part 6) — never wired into
`scheduler.ts`, never auto-firing in response to a real request, never modifying
`server/src/services/scheduler.ts`'s cron registrations. This is a deliberate,
verified-in-code constraint carried through every test this phase, not just a stated
intention — see `PHASE5_COMPLETION_REPORT.md` §14/§17 for the specific tests that assert
`SCHEDULE_TRIGGER` continues to be refused by default.

## Summary table

| System | Status | Touched by Phase 5? |
|---|---|---|
| `server/src/services/scheduler.ts` | Live | No |
| `agent_core/integrations/automation_trigger.py` | Live (Phase 3) | Reused/extended, not replaced |
| `agents/orchestrator.py::MasterOrchestrator` | Live (Command Center) | No |
| `run_daily_alerts.py` family | Legacy | No |
| `alerts/alert_agent.py` | Orphaned | No |
| `live_sync.py` schedule-thread | Orphaned | No |
| `setup_backup_scheduler.bat` | Separate, unconsolidated | No |
