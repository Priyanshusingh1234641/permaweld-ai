# Phase 59 — Payment Collection Intelligence & Cash Flow Monitoring

## Overall verdict: **PASS WITH LIMITATIONS**

Every required check in the brief (backend/Express/frontend tests, TypeScript, ESLint, production build, live RBAC/Kill-Switch/scheduler verification, data-integrity confirmation) was actually executed and passed. The "WITH LIMITATIONS" qualifier is about **real data availability in this environment**, not an incomplete check: the live production outstanding data has no due-date column and no payment-receipt records exist yet, so two of the four capabilities (near-term cash visibility, recorded receipts) correctly return honest "not available" / empty results against real data right now, and could only be exercised against genuine non-empty data via the automated test suite's synthetic fixtures. This is disclosed in detail below, with evidence, rather than presented as a clean PASS.

## 1. Repository and architecture audit (summary)

A full audit (documented in this session, not re-duplicated here) confirmed:
- **Outstanding data**: `smart_accounts.load_outstanding()` (real per-bill data, used by `OutstandingAgent`/`agent_core/outstanding_intelligence/*`) is the authoritative source Phase 59 reuses. Its real columns in this environment: `bill_date, ref_no, client_name, pending_amount, days_0_30...days_180_360` — **no `due_date` column exists in the real workbook**, confirmed by direct inspection (`due_date` and `overdue_days` are already `null`/absent in the existing, unmodified `outstanding_intelligence` output too — this is a pre-existing real-data characteristic, not a Phase 59 defect).
- **Collection priority/risk scoring already exists** (`agent_core/agents/_shared_outstanding_risk.py::classify_client_risk()`, surfaced via `agent_core/outstanding_intelligence/customer_intelligence.py::build_customer_table()`) — Phase 59 reuses this directly via `get_current_outstanding_intelligence()`, never recomputing risk.
- **No independently verifiable, bill-wise payment-receipt ledger exists anywhere in the codebase** (confirmed by Phase 57's own `report_engine.py` docstring and by direct search). Two real, partial, customer-level mechanisms exist instead: (a) a manual desk3 payment-recording form/endpoint (`outstanding_entries.xlsx`, currently unread by anything) and (b) real Tally Receipt/Payment vouchers already ingested into `agent_core.tally_history` and already exposed read-only via `agent_core.customer_history.timeline.build_customer_timeline()`.
- **Existing daily-snapshot infrastructure** (`agent_core/snapshots/` + `snapshotScheduler.ts`, 7am) already provides outstanding trend/comparison, already exposed via `outstanding_intelligence/comparison`. Phase 59 does not duplicate this.
- **7 existing isolated schedulers** in `server/src/index.ts`. Phase 59 adds one more isolated file rather than folding into an unrelated domain's scheduler, matching the established one-file-per-concern convention; this tradeoff is documented in the scheduler file's own header comment.
- **No generic audit-log module exists** — every store keeps its own append-only `history` array; Phase 59 follows the same convention.

## 2. Implemented files and features

**New — `agent_core/collection_intelligence/` package** (pure, no fastapi_service import):
- `__init__.py`
- `receipts_source.py` — reads real manual desk3 entries (`outstanding_entries.xlsx`, if present) and real Tally RECEIPT/PAYMENT events (via the existing `build_customer_timeline()`), never merges or fabricates a combined total.
- `cash_visibility.py` — buckets real per-bill outstanding rows by real `due_date` (never the `.clip(lower=0)`'d `overdue_days`); bills with no due date are excluded and reported separately, never guessed.
- `collection_config_store.py` — MD-only config: `auto_task_creation_enabled` (default `false`), `auto_task_min_risk` (default `HIGH`), `default_task_due_in_days`.

**Extended (backward-compatible) — Phase 58 infrastructure, reused not duplicated**:
- `agent_core/quotation_followup/followup_task_store.py` — added `task_type` (`"quotation"` default / `"collection"`), `related_reference`, `related_amount` fields; `ROLE_SETS_BY_TASK_TYPE` so collection tasks require `md`/`desk3` while quotation tasks still require `md`/`desk1`/`desk2` — reusing the same store never broadens either domain's RBAC. `update_task()` now checks the role against the **stored** task's own `task_type`, never a caller-supplied one. Added `has_open_task_for_customer()` / `list_for_customer()`.
- `agent_core/quotation_followup/internal_notifications.py` — `push_internal_notification()` gained optional `from_desk`/`id_prefix` parameters (defaults unchanged) so Phase 59 can reuse the exact same notification channel/dedup mechanism under its own desk identity (`collection_intelligence`, `COL_` prefix) instead of impersonating Phase 58.

**FastAPI layer**:
- `fastapi_service/services/collection_intelligence_service.py` — orchestration: composes `get_current_outstanding_intelligence()` (existing, unmodified) + `cash_visibility` + per-customer open-task flag for the dashboard; Kill-Switch-gated, idempotent `sweep_now()`.
- `fastapi_service/routers/collection_intelligence.py` — `GET /dashboard`, `GET /receipts/{client}`, `GET|POST /tasks`, `POST /tasks/{id}`, `GET|POST /config`, `POST /sweep`.
- `fastapi_service/main.py` — one import + one `include_router` line.

**Express layer**:
- `server/src/routes/collectionIntelligence.routes.ts` — `requireRole("md","desk3")`; `/config` POST and `/sweep` additionally `requireRole("md")`.
- `server/src/services/collectionFollowupScheduler.ts` — new isolated scheduler, hourly at `:15` (offset from Phase 58's `:00` to avoid tick pile-up), calls the same idempotent sweep endpoint the manual button calls.
- `server/src/app.ts`, `server/src/index.ts` — wiring, inside the existing `acquireSchedulerLock()` block.

**Frontend — extends the existing Outstanding page, no new route/nav item**:
- `next-app/types/collection-intelligence.ts`, `next-app/lib/api/collection-intelligence.ts`, `next-app/hooks/use-collection-intelligence.ts`.
- `next-app/components/outstanding/collection-detail-dialog.tsx` — receipts (both sources, distinctly labeled) + task creation for one customer.
- `next-app/components/outstanding/customer-intelligence-table.tsx` — added an optional `onSelectCustomer` callback/column (backward-compatible; existing callers unaffected).
- `next-app/app/(dashboard)/outstanding/page.tsx` — added "Near-term Cash Visibility", "Collection Follow-up Tasks", and (md-only) "Collection Sweep" / "Collection Configuration" cards to the **existing** page.

## 3. Data sources and calculation methodology

| Metric | Source | Methodology |
|---|---|---|
| Collection priority / risk | `agent_core.agents._shared_outstanding_risk.classify_client_risk()` via `get_current_outstanding_intelligence()` | **Reused verbatim** — not recomputed |
| Near-term cash visibility buckets | `smart_accounts.load_outstanding()`'s real `due_date`/`pending_amount` | `(due_date − today).days`, bucketed; bills with no due date excluded and reported separately; never a forecast or probability |
| Recorded receipts (manual) | `data/desk3_accounts/outstanding_entries.xlsx` | Read-only, real desk3-entered rows; labeled "self-reported, not independently verified" |
| Recorded receipts (Tally) | `agent_core.tally_history` via `build_customer_timeline()` | Real Tally RECEIPT/PAYMENT vouchers, exact-name-matched; labeled "customer-level only, never bill-wise" |
| Outstanding source freshness | `agent_core.data_ingestion.freshness.get_source_status_store()` | Reused verbatim (Phase 55) |

## 4. Actual vs. derived vs. unavailable metrics

- **Actual (real, sourced, unmodified)**: collection priority rank, risk level, total outstanding, aging buckets, overdue-bill counts — all from the existing `OutstandingAgent` pipeline, byte-for-byte identical to what `/outstanding` already showed before Phase 59.
- **Derived (computed here, explicitly labeled, never presented as observed)**: cash-visibility bucket totals (a due-date bucketing of real amounts, not a forecast).
- **Unavailable, honestly reported as such (not fabricated)**:
  - Near-term cash visibility in **this real environment**: `DATA_NOT_AVAILABLE` because the real `outstanding_data.xlsx` has no due-date column at all (confirmed live, see §7).
  - Bill-level receipt/settlement reconciliation: never available anywhere in this codebase — stated explicitly on every receipts response (`bill_level_settlement_available: false`).
  - Recorded receipts in this real environment: both sources return empty lists live (no manual entries file exists yet; no Tally sync has been run in this environment) — an honest empty state, not an error.

## 5. Tests executed and exact results

| Suite | Result |
|---|---|
| **Full backend suite** (`.venv/Scripts/python.exe -m pytest tests/ -q`) | **1489 passed**, 178 subtests passed, 2 pre-existing unrelated warnings, 0 failed — 41m48s |
| Phase 59 dedicated backend tests (`tests/test_phase59_collection_intelligence.py`) | **30/30 passed** (included in the 1489 above) |
| Phase 58 regression (`tests/test_phase58_quotation_followup.py`) | **45/45 passed** (included above) — confirms the `followup_task_store`/`internal_notifications` extension is fully backward-compatible |
| Full Express suite (`vitest run --no-file-parallelism`) | **254/254 passed** (234 prior baseline + 20 new) |
| Phase 59 dedicated Express tests (routes + scheduler) | **20/20 passed** (included above) |
| Full Next.js frontend suite (`vitest run --no-file-parallelism`) | **628/628 passed** (616 prior baseline + 12 new) |
| Phase 59 dedicated frontend test (`collection-intelligence-page.test.tsx`) | **12/12 passed** (included above) |

Backend test coverage includes: real due-date bucketing correctness, "due today ≠ overdue" edge case, unknown-due-date exclusion (never guessed), `DATA_NOT_AVAILABLE` on empty/malformed source, manual-entries file-absent honest empty state, exact-normalized-name filtering (never fuzzy), real Tally RECEIPT/PAYMENT filtering (never unrelated event types), domain-separated RBAC on the reused task store (sales role cannot touch collection tasks and vice versa, verified both directions), update-role-check against the *stored* task_type (not caller-supplied), open-task idempotency scoped by task_type, MD-only config with invalid-risk-level rejection, dashboard RBAC, Kill-Switch skip, disabled-by-default sweep is a **provably** pure no-op (asserts the outstanding-intelligence call is never even made), enabled-sweep creates tasks only at/above the configured risk threshold, sweep idempotency (no duplicate task on a second run), cross-domain task-update rejection (a collection endpoint cannot touch a quotation task).

Frontend test coverage includes: desk3/md/RBAC-gated section visibility, real cash-visibility bucket rendering, honest `DATA_NOT_AVAILABLE` state, unknown-due-date-excluded disclosure, empty/populated task list states, task completion, sweep completed/skipped real-result display (never a fabricated success), receipts dialog showing both real sources distinctly with their notes, task creation from the dialog with the real outstanding amount attached, and an explicit assertion that no send-email/send-WhatsApp control exists anywhere on the page.

## 6. TypeScript, ESLint, and build results

- `npx tsc -p .` (Express): clean.
- `npx tsc --noEmit` (Next.js): clean.
- `npx eslint .` on all new/changed frontend files: clean (after fixing one unescaped-entity and one unused-import finding during development).
- `npm run build` (Next.js production build): succeeded, 56/56 static pages generated. **No new route appears** — `/outstanding` is the only route touched, confirming the "extend, don't duplicate" requirement was followed structurally, not just by intent.

## 7. Live API and RBAC verification (read-only)

All three services (FastAPI, Express, Next.js) were stopped and restarted cleanly in production mode (`.venv/Scripts/python.exe -m uvicorn main:app` from `fastapi_service/`, `node dist/index.js`, `next start`); Express startup log confirms `Collection follow-up scheduler started: hourly collection-task sweep — isolated from other schedulers` alongside all 8 schedulers (7 pre-existing + this one), unaffected.

Using real short-lived JWTs minted via `signAccessToken()` (never a password reset):

| Check | Result |
|---|---|
| `GET /api/collection-intelligence/dashboard` as `md` | **200** — real data: 55 customers with outstanding, real names (e.g. `Demo Customer 13`, ₹4,008,618.83, `CRITICAL`), real risk source string |
| `GET /api/collection-intelligence/dashboard` as `desk3` | **200** (allowed) |
| `GET /api/collection-intelligence/dashboard` as `desk1` | **403** (denied — RBAC enforced live, not just in tests) |
| `POST /api/collection-intelligence/sweep` as `desk3` | **403** (md-only gate enforced live) |
| `POST /api/collection-intelligence/sweep` as `md` | **200**, exact body `{"status":"completed","tasks_created":[],"notifications_sent":[]}` — a real, safe no-op because `auto_task_creation_enabled` is `false` by default |
| `GET /api/collection-intelligence/tasks` as `md` | **200**, `{"tasks":[]}` (none exist) |
| `GET /api/collection-intelligence/config` as `md` | **200**, real defaults (`auto_task_creation_enabled: false`, `auto_task_min_risk: "HIGH"`, `default_task_due_in_days: 3`) |
| `GET /api/collection-intelligence/receipts/Demo Customer 13` as `md` | **200**, `manual_entries: []`, `tally_vouchers: []` — honest empty state (see §4), both notes present, `bill_level_settlement_available: false` |
| `cash_visibility` field of the live dashboard | `status: "DATA_NOT_AVAILABLE"` — confirmed by direct inspection that the real `outstanding_data.xlsx` has **no `due_date` column** (`columns: ['bill_date','ref_no','client_name','Unnamed: 3','pending_amount','days_0_30',...]`) — correct, honest behavior, not a bug |
| `outstanding_freshness` field of the live dashboard | Real: `status: "FRESH"`, real hash, real `last_checked_at`/`last_successful_refresh_at` from the existing Phase 55 freshness store |

## 8. Kill Switch and scheduler verification

- Real Kill Switch state checked directly before the live sweep call: `agent_core.operations.kill_switch.get_kill_switch().is_active == False`.
- With the Kill Switch inactive, the sweep proceeded to its real logic and returned the safe no-op above (proved by 30 backend tests that the Kill-Switch-active path returns `{"status":"skipped","reason":"Automation kill switch is active.",...}` without ever reaching the outstanding-intelligence call — not exercised live in this session to avoid deliberately flipping a shared operational switch for a test).
- The new `collectionFollowupScheduler.ts` registered successfully at startup (confirmed in the Express log) on its own isolated hourly (`:15`) schedule, independent of the other 7 schedulers.
- Structural check (in the dedicated Express test suite) confirms the scheduler file contains no `send.?email`/`send.?whatsapp` pattern — external messaging is not merely disabled by config, it does not exist in this code path at all.

## 9. Confirmation: authoritative data was NOT changed

Hashes captured immediately before and after the full live-verification sequence (including the one live `POST /sweep` call):

| File | Before | After |
|---|---|---|
| `data/desk3_accounts/outstanding_data.xlsx` | `35b29333…` | `35b29333…` (identical) |
| `data/quotations/quote_log.json` | `bc1c493d…` | `bc1c493d…` (identical) |
| `data/cross_desk_notifications.json` | `bf41a9a4…`, 27 entries | `bf41a9a4…`, 27 entries (identical — no new `collection_intelligence`-authored entry) |

`data/collection_intelligence/` (the config store's directory) was **never created** — the config endpoint was only ever read, never written, during this session's live verification. `data/quotation_followup/followup_tasks.json` also does not exist — no collection or quotation task was ever created against real/live data in this session.

## 10. Known limitations and remaining work

- **Near-term cash visibility cannot be demonstrated against real non-empty data in this environment** — the real `outstanding_data.xlsx` has no due-date column. The feature is fully implemented and correctly tested against synthetic due-date fixtures (6 dedicated bucket-correctness tests), and correctly reports `DATA_NOT_AVAILABLE` rather than fabricating a bucket on the real file. If a due-date column is added to the real workbook in the future, this feature activates with no code change.
- **Recorded receipts return empty for every customer in this environment** — no manual `outstanding_entries.xlsx` rows have been entered yet, and no Tally sync has been run (Tally history store is empty). Both are real, pre-existing environment characteristics documented by earlier phases, not introduced by Phase 59.
- **No bill-wise (invoice-level) receipt reconciliation exists or is claimed anywhere** — by design, per the brief's own instruction not to fabricate one. Every receipts response states this explicitly.
- **Manual `outstanding_entries.xlsx` receipts are self-reported, never bank/Tally-verified** — labeled as such on every response, never presented as a confirmed settlement.
- **Kill-Switch-active path was verified via the automated test suite, not by live-flipping the real switch** — flipping a real, shared operational Kill Switch purely to observe a sweep-skip response was judged an unnecessary and unjustified live side effect on shared infrastructure; the 30-test suite covers this path directly and precisely.
- **No Phase 60 work was started.**
