# Smart Features Phase 7 — Architecture Audit

Performed BEFORE any Phase 7 code was written, per the explicit instruction not to trust prior completion reports blindly. Findings below are code-verified (file:line citations from direct reads and three parallel research passes over `agent_core/`, `fastapi_service/`, `server/`, and `next-app/`), not restated from `.md` reports.

## 1. Phase 1–6 status — genuinely present, verified structurally

Re-ran, from a cold session, everything Phase 6's own report claimed:
- `next-app` test suite: 33 files / 276 tests, all passing (`npx vitest run` from `next-app/`).
- `npx tsc --noEmit` — clean. `npx eslint .` — clean. `npm run build` — succeeds, 45 routes.
- Spot-checked `lib/voice/query-responses.ts`, `lib/voice/voice-permissions.ts`, `lib/voice/command-intents.ts`, `lib/domain/roles.ts` against the Phase 6 reports' claims — outstanding responses only speak `total_outstanding` when `data_quality === "real"`; every intent's `roles` is imported verbatim from `lib/domain/roles.ts`; all 7 blocked intents carry `roles: []` and no `route`; `app/(dashboard)/layout.tsx` mounts `<VoiceAssistant />` and `<VoiceWelcome />`.
- `web/` confirmed untouched (`git status`/`git diff --stat -- web` show only untracked, zero modifications) both before and after this phase's work.

Conclusion: Phase 6 is real, not fabricated. Phase 7 builds on it as-is.

## 2. Real backend data sources (code-verified)

| Source | Route | Role gate | Key fields |
|---|---|---|---|
| OutstandingAgent (authoritative) | `GET /outstanding-intelligence/current` | md, desk3 (`ACCOUNTS_ROLES`) | `outstanding_agent_result.data.total_outstanding.{total_outstanding,data_quality}`, `alerts[]` (severity UPPERCASE) |
| Smart Stock Intelligence | `GET /stock-intelligence/current` | md, desk4 (`STOCK_ROLES`) | `health_summary`, `alerts[]` |
| Smart Quotation Intelligence | `GET /quotation/intelligence-summary` | md, desk1, desk2 (`QUOTATION_ROLES`) | `total_quotations`, `possible_duplicates.{count,groups}`, `draft_quotations` (genuinely `DATA_NOT_AVAILABLE`) |
| Daily Business Intelligence | `POST /agent-core-test/daily-summary` | md-only | composes `sales_intelligence_agent`, `outstanding_agent`, `inventory_agent`, `business_monitoring_agent` via the same `_dispatch()` every single-agent endpoint uses; `briefing.sections.{sales,outstanding,stock,risks,actions}` |
| Agent Core health/status | `GET /agent-core/operations/{health,automation-status,kill-switch}` | md-only, router-wide | `AutomationStatus` (recent_failures, circuit_breakers, component_health) |
| Sales Intelligence | `agent_core/agents/sales_intelligence_agent.py` (via daily-summary's `sales` field) | md, desk1 (agent registry) | real, distinct from raw sales CRUD |
| Daily Historical Snapshots | `GET /api/daily-snapshot/{list,comparison}` | md-only | `build_daily_comparison()` already handles zero/one/two-snapshot cases explicitly (`agent_core/snapshots/snapshot_comparison.py`) |

**Known non-authoritative figure**: a ~₹2.45 crore SQLite Forecasting outstanding figure, surfaced only inside `agent_core/orchestration/insight_combiner.py::check_outstanding_discrepancy()`, which runs only when `outstanding_agent` and `forecasting_agent` are dispatched together in the same workflow (`POST /agent-core-test/workflow/test`). **Not exposed by any production endpoint today.** Phase 7 never calls this workflow-test endpoint to manufacture a discrepancy (Part 5's explicit instruction) — it reuses the existing, already-wired signal instead (see §4).

**Legacy, non-authoritative alert endpoint found**: `GET /alerts` (Express `alerts.routes.ts` → FastAPI `alerts.py`) reads raw dataframes directly (`utils.outstanding_loader`, `utils.stock_loader`), bypassing OutstandingAgent/Smart Stock Intelligence entirely, and has **no role/desk filtering** (`requireAuth` only). This is a pre-Phase-3 endpoint, unrelated to and not reused by Phase 7's Alert Center — flagged here so it is never mistaken for an authoritative alert source. See `PHASE7_KNOWN_LIMITATIONS.md`.

## 3. Safety architecture (code-verified)

- **Approval Engine** (`agent_core/approval/approval_models.py`): `ApprovalState` enum is exactly `PENDING, UNDER_REVIEW, APPROVED, REJECTED, EXPIRED, EXECUTED, FAILED`. In-memory singleton, idempotent create-by-`candidate_id`. All approval endpoints are md-gated (`role != "md"` → 403); execute is additionally rate-limited.
- **Kill Switch** (`agent_core/operations/kill_switch.py`): disk-persisted (the one deliberate exception to in-memory convention), checked before every orchestrator run, change requires `role == "md"`.
- **Safe Action Framework** (`agent_core/actions/{action_types,safe_action_executor}.py`): 6 record-only `SafeActionType` members; a separate `FORBIDDEN_ACTION_TYPES` frozenset (payments, Tally writes, invoice/balance/price changes, purchases, external messages) is checked first and structurally cannot be selected. Execute requires role → not-forbidden → action-available → approval exists → `state == APPROVED`, in that order.
- **Circuit Breaker / Retry / Rate Limit**: real, in-memory, already wired (`circuit_breaker.py`, `rate_limiter.py`); login is separately rate-limited (5/15min) in `server/src/index.ts`.
- **Event deduplication** (`agent_core/automation/event_deduplication.py`): real, fingerprint = `f"{event_type}:{source}"`, 5-minute window, in-memory. This dedups `AutomationEvent`s feeding the orchestrator — **not** a generic alert store. No existing alert-center/alert-ID abstraction exists anywhere in the codebase before this phase.
- Confirmed: no code path outside `SafeActionExecutor.execute()` can write anything; forbidden action types cannot be coerced into a `SafeActionType`; no autonomous payment/Tally-write/invoice/purchase/messaging call exists anywhere under `agent_core/` or `fastapi_service/`.

## 4. Existing frontend infrastructure directly relevant to Phase 7 (reused, not duplicated)

- `app/(dashboard)/insights/page.tsx` already groups `ApprovalCandidate`s by `risk_level` and already checks `hasDataSourceDiscrepancy(a.context.reason)` (`components/shared/discrepancy-warning.tsx`) to show a `DiscrepancyNotice` — this IS the existing, already-wired discrepancy-warning mechanism Part 5 refers to. Phase 7 reuses this exact function rather than inventing a new discrepancy detector.
- `components/dashboard/daily-business-intelligence.tsx` already renders a "Compared With Previous Snapshot" section using `useDailyComparison()`, with an honest `DATA_NOT_AVAILABLE` fallback showing the backend's own `reason` string (already distinguishes zero-snapshot vs one-snapshot messages).
- `OutstandingAlertsList` / `StockAlertsList` already render each domain's own `alerts[]` on their own dedicated pages — confirmed no existing page aggregates alerts *across* domains.
- `types/automation.ts::AutomationStatus` already exposes `recent_failures` (`FailureRecord`, with a real `recoverable` boolean) and `circuit_breakers` (`CircuitBreakerState`) — reusable, real signals for automation-category alerts.

## 5. Architecture decision: no new backend endpoints

Every data source Phase 7 needs (Sales, Outstanding, Stock, Quotation, Historical Snapshots, Agent Core health, discrepancy flags) already has a real, authoritative, already-role-gated endpoint. Composing them is therefore done **entirely in `next-app/`**, following the exact precedent Phase 6 established (client-side composition of already-authoritative sources, zero new backend surface). This was a considered choice, not an oversight — see `MANAGEMENT_COMMAND_CENTER_ARCHITECTURE.md` §Decision and `SMART_PHASE7_DATA_AUTHORITY_REPORT.md`. No genuine business-rule gap required a new backend calculation; where a new field was genuinely needed (a common alert shape, a severity for domains that don't naturally have one), it is documented as a fixed, transparent mapping, never a computed financial formula — see `SMART_ALERT_CENTER_RULES.md`.
