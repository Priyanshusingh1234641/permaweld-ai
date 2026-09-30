# Smart Features Phase 2 — Implementation Report

**Scope:** Real Daily Historical Snapshot Infrastructure, per the user's Phase 2 instruction. Builds a persistent, idempotent, once-per-day DailySnapshot system and a read-only historical comparison API/UI on top of it — the missing piece Phase 1 explicitly identified and deferred ("Change since yesterday: DATA NOT AVAILABLE"). No quotation, voice, WhatsApp/Gmail automation, payment, Tally-write, or scheduler-migration work was touched.

## 1. Files created

**Python / agent_core (framework-agnostic, the real logic):**
- `agent_core/snapshots/__init__.py`
- `agent_core/snapshots/daily_snapshot_store.py` — `DailySnapshotStore` (JSON persistence, idempotent upsert-by-date)
- `agent_core/snapshots/snapshot_capture.py` — `capture_daily_snapshot()` (dispatches OutstandingAgent + InventoryAgent, reuses the sales accessor)
- `agent_core/snapshots/snapshot_comparison.py` — `build_daily_comparison()` (latest-vs-previous comparison, with the sales-specific anti-fabrication guard)

**FastAPI:**
- `fastapi_service/routers/daily_snapshot.py` — `/capture`, `/list`, `/comparison`

**Express:**
- `server/src/routes/dailySnapshot.routes.ts` — proxies the 3 routes above, md-only
- `server/src/services/snapshotScheduler.ts` — the isolated, new 4th cron job (see §11)

**Tests:**
- `tests/test_smart_phase2_daily_snapshot.py` (23 tests)
- `next-app/tests/daily-snapshot.test.tsx` (8 tests)

**Frontend:**
- `next-app/types/daily-snapshot.ts`
- `next-app/lib/api/daily-snapshot.ts`
- `next-app/hooks/use-daily-snapshot.ts`
- `next-app/components/dashboard/metric-comparison-tile.tsx`
- `next-app/components/charts/outstanding-history-chart.tsx`
- `next-app/app/(dashboard)/historical-intelligence/page.tsx`

**Documentation:** this report, `DAILY_SNAPSHOT_DATA_MODEL.md`, `HISTORICAL_INTELLIGENCE_REPORT.md`, `SMART_PHASE2_TEST_REPORT.md`.

## 2. Files modified

- `agent_core/agents/_shared_sales_data.py` — added `most_recent_recorded_day()`, moved verbatim from `fastapi_service/services/daily_summary.py` so `agent_core/snapshots/snapshot_capture.py` can reuse it without `agent_core` depending on `fastapi_service` (a layering fix, not a behavior change — see §17).
- `fastapi_service/services/daily_summary.py` — `compute_most_recent_sales_day()` is now a 3-line thin wrapper around the function above; identical name, signature, and behavior, so all 11 Phase 1 tests pass unmodified.
- `fastapi_service/routers/agent_core_test.py` — no change to existing endpoints; unrelated to this phase's new router.
- `fastapi_service/main.py` — one new import, one new `app.include_router(daily_snapshot.router, prefix="/daily-snapshot")` line.
- `server/src/index.ts` — one new route import/registration, one new scheduler import/start call.
- `next-app/components/dashboard/daily-business-intelligence.tsx` — added the "Compared With Previous Snapshot" section (4 comparison tiles + comparison date), reusing `useDailyComparison()`.
- `next-app/lib/utils/format.ts` — added `formatLongDate()`.
- `next-app/components/layout/nav-config.ts` — added "Historical Intelligence" under the existing Intelligence group.
- `next-app/tests/nav-config.test.ts`, `next-app/tests/role-permissions.test.ts` — extended to cover the new nav item/role reuse.
- `next-app/tests/daily-business-intelligence.test.tsx` — extended with a `getDailyComparison` mock default and 2 new tests.

**No file under `web/` was touched. No existing endpoint's business calculation was changed.**

## 3. Storage architecture chosen

A plain JSON file, keyed by ISO date, at `data/agent_reports/daily_snapshots.json` — see `DAILY_SNAPSHOT_DATA_MODEL.md` for the full inspection-and-decision trail (SQLite schema, existing JSON persistence, activity logs all reviewed before deciding).

## 4. Why that storage was chosen

Three independent existing precedents (`activity_logging.py`, `kill_switch.py`, `safe_action_executor.py`) already use exactly this pattern for `agent_core` state; SQLite's only existing table set (`permaweld.db`) is a separate, already-known-stale artifact that a new authoritative table would risk being confused with. Full reasoning in `DAILY_SNAPSHOT_DATA_MODEL.md`.

## 5. Snapshot data sources

| Section | Source | Same code path as |
|---|---|---|
| Sales | `agent_core.agents._shared_sales_data.most_recent_recorded_day()` | Phase 1's `daily_summary.py` (now delegates to the same function) |
| Outstanding | `OutstandingAgent` dispatched with `capabilities=["TOTAL_OUTSTANDING"]` | Identical to Phase 1's dashboard |
| Inventory | `InventoryAgent` dispatched with `modes=["SUMMARY"]` | Identical to Phase 1's dashboard |

## 6. Authoritative data sources

Outstanding: `smart_accounts.calculate_outstanding_analysis()`, reached only through `OutstandingAgent` — no parallel calculation, live-verified this phase to match exactly (₹17,534,732.53).

## 7. Excluded data sources

`BusinessMonitoringAgent`'s own `"outstanding"` and `"inventory"` signals (separate code paths — `_shared_financial_data.load_correct_outstanding()` and duplicate `get_stock_summary()` calls respectively), the SQLite `outstanding` table, any billing-register-derived figure, and the stale SQLite stock-value figure. Full detail and live-verified evidence in `DAILY_SNAPSHOT_DATA_MODEL.md`.

## 8. Historical comparison behavior

Compares the two most recently captured snapshots that actually exist — never "today vs. yesterday" by calendar assumption. If a day is skipped, the comparison still runs against the real previous snapshot, correctly labeled by its real date. Each metric comparison includes `current_value`, `previous_value`, `absolute_change`, `percentage_change` (or `null` when the previous value is 0), `previous_snapshot_date`, and `status`. Sales has an additional guard: if the underlying "most recent recorded sales day" hasn't advanced between the two snapshots, the comparison is `DATA_NOT_AVAILABLE` with an explicit reason, rather than a fabricated "zero change" — live-verified this phase (see §18/test report).

## 9. First-day behavior

Zero snapshots → `DATA_NOT_AVAILABLE` for the whole comparison, live-verified. One snapshot → still `DATA_NOT_AVAILABLE` for every metric, with the honest reason "Only one snapshot exists — a historical comparison requires at least two," live-verified. Neither case ever returns a `current_value` key or an implied zero change.

## 10. Idempotency behavior

Option A (update in place) chosen over Option B (reject duplicates) — see `DAILY_SNAPSHOT_DATA_MODEL.md` for the reasoning. Live-verified: capturing the same date twice, with the trigger metadata changed the second time, resulted in exactly one stored record, `created_at` unchanged, everything else updated.

## 11. Scheduler decision

**A new, fully isolated 4th cron job was added** (`server/src/services/snapshotScheduler.ts`, 7 AM daily), in its own file, sharing zero code with `services/scheduler.ts`'s 3 existing jobs (`dailyAlertCheck`, `eveningSummary`, `autoStockReport`) — that file was not modified. This was judged safe to add (not merely designed and left disabled) because:
- It performs **zero external actions** — no email, no WhatsApp, no business-record write. Its only write is the same isolated JSON upsert every other path in this feature performs.
- It is therefore the same risk class as activity logging, which is also not gated by the kill switch / approval engine / safe action framework — those exist specifically to gate risky *actions*, and there is no action here to gate.
- It was **not** wired through `MultiAgentOrchestrator` for the same reason: that pipeline exists to route risk-classified findings to a human approval step, and a data-recording job with no risk to classify would be forced through unrelated machinery for no safety benefit.

This is fully reversible: removing the one `startSnapshotScheduler();` line in `server/src/index.ts` disables it entirely with no other side effects, if the user prefers a different decision.

## 12. Features genuinely working

- Idempotent daily snapshot capture (manual, via the Historical Intelligence page's button, and scheduled, via the isolated 7 AM job).
- Real, live-verified historical comparison for outstanding, sales, low-stock count, and out-of-stock count.
- Honest first-day / first-snapshot behavior — no fabricated data at any stage.
- A new Historical Intelligence page: comparison tiles, an outstanding-over-time chart (only once ≥2 real points exist), and a full snapshot log table.
- The main dashboard's Daily Business Intelligence card now shows a "Compared With Previous Snapshot" section, reusing the same comparison data and components.
- md-only role gate, enforced identically at Express and FastAPI layers, live-verified (401/403).

## 13. Features unavailable (and shown as such)

- Comparison for any date range beyond "the two most recently captured snapshots" — no multi-day trend arithmetic beyond the single-step comparison was built this phase.
- Backfilled history for dates before this system existed — impossible by construction (there is no historical source to backfill from), and not attempted.

## 14. Known limitations

- Full Express-layer live verification with a real authenticated `md` JWT was not performed (see `SMART_PHASE2_TEST_REPORT.md`) — identical, previously-accepted limitation from Phase 1.
- The snapshot store's file path is cwd-relative (an existing, pre-Phase-2 characteristic shared with `kill_switch.py`/`safe_action_executor.py` — not something Phase 2 introduced or fixed; see §17).
- History depth is limited to however long this system has been running; no synthetic backfill exists or was created.

## 15. Tests passed

365/365 backend (342 baseline + 23 new), 152/152 frontend (142 baseline + 10 new). TypeScript, lint, and production build all clean. Full breakdown in `SMART_PHASE2_TEST_REPORT.md`.

## 16. Live verification performed

Full snapshot lifecycle (Day-1 unavailable → capture → Day-2 comparison → duplicate-capture idempotency → list count) executed against the actual running FastAPI server, plus role/secret gate checks (401/403) at both FastAPI and Express layers. Full transcript in `SMART_PHASE2_TEST_REPORT.md`. Test artifacts were removed from the real persisted store afterward so it starts genuinely empty.

## 17. Bugs discovered

**None requiring a fix.** One pre-existing architectural characteristic was newly noticed while placing this phase's own store file: `agent_core`'s JSON persistence modules (`kill_switch.py`, `safe_action_executor.py`, and now `daily_snapshot_store.py`) all resolve their `data/agent_reports/` path relative to the process's working directory, which for the real FastAPI process is `fastapi_service/` — so all three actually persist under `fastapi_service/data/agent_reports/`, not the repo-root `data/agent_reports/`. This is not a Phase 2 bug: it is consistent, already-existing, already-accepted behavior across two prior phases, confirmed by finding `automation_kill_switch.json` and `safe_action_records.json` already living at that same path. `daily_snapshot_store.py` deliberately matches this existing convention rather than silently deviating from it (which would itself have been an undocumented, unrequested architecture change). No fix was made, per the instruction not to modify unrelated business logic without proven impact — this does not block Phase 2 in any way, and "fixing" it would be an out-of-scope change to already-shipped Phase 6/7 code.

A second observation, already documented in `DAILY_INTELLIGENCE_DATA_AUTHORITY_REPORT.md` §2 from Phase 1 and reconfirmed here: `BusinessMonitoringAgent`'s own outstanding computation still currently matches the authoritative figure exactly. This remains a documented design-awareness item, not a bug, and Phase 2's snapshot capture continues to avoid it entirely (§7).

## 18. Bugs fixed

None. The `_shared_sales_data.py` refactor (§2) is a code-organization move (relocating already-correct, already-tested logic to fix a layering direction issue before it could cause one), not a bug fix — behavior is byte-for-byte unchanged, confirmed by all 11 pre-existing Phase 1 tests passing against the refactored code without modification.

## 19. Backend changes

Three new additive endpoints (`/daily-snapshot/capture`, `/list`, `/comparison`), one new agent_core subpackage (framework-agnostic, independently testable), one new isolated scheduler file, and one function relocation with a compatibility-preserving thin wrapper left in place. No existing endpoint, business calculation, or role permission was changed.

## 20. Frontend changes

One new page (`/historical-intelligence`), one new nav item (reusing existing role logic), two new shared components (`MetricComparisonTile`, `OutstandingHistoryChart`), and one new section added to the existing Daily Business Intelligence dashboard card. No existing page, layout, or data flow was altered beyond that one additive section.

---

STOP — Smart Features Phase 2 is complete. Smart Outstanding Automation, Smart Stock Automation, Smart Quotation, Voice Commands, Voice Greeting, and any other Phase 3 work have not been started, per instruction. Awaiting review.
