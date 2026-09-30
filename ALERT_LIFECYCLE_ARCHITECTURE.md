# Alert Lifecycle Architecture

## Why this is a SEPARATE store from Phase 8's acknowledgement store

`agent_core/alerts/alert_lifecycle_store.py` (`data/agent_reports/alert_lifecycle.json`) is new; `agent_core/alerts/alert_acknowledgement_store.py` (Phase 8, `alert_acknowledgements.json`) is **completely unmodified** — same file, same dataclass, same 28 Phase 8 tests still passing unchanged. Acknowledgement answers "has a human reviewed this"; lifecycle answers "when did this appear/disappear." The two are joined by the same deterministic `alert_id` only at the API layer (`agent_core/alerts/alert_lifecycle_service.py::list_lifecycle_for_role()`), never merged into one file or one dataclass — this was a deliberate choice over the audit's originally-sketched "one combined record" design, made to guarantee zero risk to Phase 8's already-tested, already-shipped acknowledgement behavior.

## One source of truth for alert rules, kept honest across the language boundary

`next-app/lib/domain/alert-center.ts::buildUnifiedAlerts()` (the live UI's alert computation) runs entirely client-side, in TypeScript. The new scheduled observer runs server-side, in Python, and cannot import that file. Rather than reimplementing everything, `agent_core/alerts/alert_observation.py` **reuses the real, already-server-side agent_core functions directly**:

| Category | Reused directly (zero duplication) |
|---|---|
| `outstanding` | `agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence()` — the exact same function, same `OutstandingAlert[]` shape, real severities |
| `stock` | `agent_core.stock_intelligence.stock_intelligence_service.get_current_stock_intelligence()` — same |
| `sales` | `agent_core.agents._shared_sales_data.most_recent_recorded_day()` (already extracted to agent_core in Phase 2 for the identical reason — see that module's own docstring) + a direct `sales_intelligence_agent` dispatch using the real `AgentDispatcher`/`AgentRegistry` classes |
| `automation` | `agent_core.operations.automation_status.get_automation_status()` — same |

**One deliberate, minimal exception**: `quotation`. Its real logic (`fastapi_service/routers/quotation.py::intelligence_summary()`'s client+date duplicate-grouping) lives in the FastAPI router layer, not `agent_core` — and Phase 9 is explicitly forbidden from modifying quotation calculations or refactoring that file. `agent_core/alerts/alert_observation.py::_observe_quotation()` duplicates ONLY the grouping rule (which quote numbers share a client+date) — never a financial calculation (no `grand_total`, discount, or tax math is read or computed there) — documented in the module's own docstring as a deliberate, bounded exception, not an oversight. Verified by test (`test_quotation_duplicate_grouping_never_touches_financial_fields`) that no financial field ever appears in a quotation observation.

Every id mirrors `alert-center.ts`'s exact identity formula (`${category}:${type}:${source}`, lowercased/slugified) so a lifecycle record and a live-rendered alert always refer to the same real condition — verified by cross-checking the real `alert_id` values returned by both paths during live verification (identical strings).

## `data_quality` exclusion (Phase 9 Decision 2)

`data_quality` (Approval Engine discrepancy flags) is **not observed, not stored, and never appears in lifecycle history** — confirmed structurally: no `_observe_data_quality()` function exists in `alert_observation.py`, and `APPROVED_LIFECYCLE_CATEGORIES` excludes it entirely (test-enforced: `test_data_quality_is_never_observed`). Reason: its source, `agent_core/approval/approval_engine.py`, is confirmed in-memory only (no disk I/O) — a routine FastAPI restart would make every such candidate vanish and reappear under a brand-new `candidate_id`, producing spurious "resolved" + "new" lifecycle events that describe a process restart, not a real business change. `data_quality` remains available as a **live** alert (Alert Center, Command Center's Management Attention Panel — both unchanged from Phase 7/8) — only its **persisted history** is excluded.

## Lifecycle states: honest, not forced uniform across categories

`ACTIVE` and `RESOLVED` are the only two states an alert is ever "in." `REACTIVATED` is not a status a record gets stuck in — it is the transition event recorded in `history` the instant a `RESOLVED` alert is genuinely observed again; the stored `status` normalizes back to `ACTIVE` immediately after (see `alert_lifecycle_store.py`'s own docstring). Callers wanting "recently reactivated" alerts read `history` for a trailing `"reactivated"` event (`next-app/lib/domain/alert-lifecycle.ts::wasRecentlyReactivated()`), never a separate persistent status value.

Per the audit's own finding (still true, re-confirmed): `outstanding`/`stock`/`quotation`/`sales` fit this model cleanly (each is recomputed from a durable source every time). `automation` fits with a caveat — `FailureTracker`/`CircuitBreaker` are themselves in-memory, so an automation alert "resolving" may just mean the FastAPI process restarted, not that anything was fixed; it is still tracked (unlike `data_quality`) because its underlying condition (a real failure or a real circuit-breaker trip) did genuinely happen and is worth a real record, with this caveat disclosed here and in `PHASE9_KNOWN_LIMITATIONS.md`.

## Idempotency — reuses the existing deterministic identity, never a second scheme

`AlertLifecycleStore.record_observation()` is keyed by the exact same `alert_id` `alert_observation.py` and `alert-center.ts` both compute. Repeating an observation with the identical alert set only ever updates `last_seen_at` on the SAME dict entry — it is structurally impossible for this store to create two records for one real condition. Verified by test (`test_duplicate_prevention_across_many_repeated_calls`: 10 repeated observations of the same alert produce exactly 1 stored record) and live (two real HTTP calls to `/observe` seconds apart: the second reported `"new": []`, `total_active` unchanged).

## Part D — missed observations are never inferred as continuous

`AlertLifecycleStore` records every real observation's timestamp in `meta.run_log` (capped at the last 500). `detect_gaps(expected_interval_minutes)` compares only consecutive REAL recorded timestamps — if the real elapsed gap exceeds 2× the expected cadence, it is surfaced as a genuine, disclosed gap (`{gap_start, gap_end, missed_minutes}`), never silently smoothed over. The frontend (`/alert-history`, Command Center) renders an explicit "Observation data incomplete" notice whenever `observation_gaps` is non-empty — a duration like "active for 5 days" is never asserted as continuous across a known gap; only `first_seen_at` and `last_seen_at` are shown, both real, both honest.

## What the store contains — metadata only, never business data

`LifecycleRecord` fields: `alert_id, category, type, source, severity, explanation, first_seen_at, last_seen_at, status, history`. No customer name beyond what the alert's own `source` field already carries, no rupee amount, no stock quantity, no quote financial figure. Verified by test (`test_lifecycle_store_never_contains_financial_fields`).

## Persistence convention

Reuses the exact durable-JSON-file pattern every other store in `agent_core/alerts/`/`agent_core/operations/` already uses — `data/agent_reports/alert_lifecycle.json`, a plain dict loaded lazily and rewritten wholesale on each change. No SQLite was introduced. See `ALERT_HISTORY_DATA_MODEL.md` for the exact schema.

## Genuine bug found and fixed during this phase

`agent_core/alerts/alert_observation.py`'s quotation observer initially used a **relative** path (`Path("data") / "quotations" / "quote_log.json"`). The real FastAPI service is launched with `cwd=fastapi_service/` (per `package.json`'s `"dev:py"` script) — a relative path there resolves to `fastapi_service/data/quotations/...`, which does not exist, so this would have silently returned zero quotation alerts in production forever. Caught during this phase's own live testing (observed 1 quotation alert when tested from repo-root cwd, 0 when tested from the real service's cwd). Fixed to use the exact same **absolute** path `quotation.py` itself already uses (`fastapi_service/routers/quotation.py::QUOTE_LOG`). This same investigation also surfaced a pre-existing, unrelated stray `fastapi_service/data/agent_reports/` directory (containing real Phase 6-era `automation_kill_switch.json`/`safe_action_records.json` state, dated before this session) distinct from the repo-root `data/agent_reports/` directory some standalone scripts use — documented in `PHASE9_KNOWN_LIMITATIONS.md` as a pre-existing architectural quirk, not something Phase 9 was asked to reconcile.
