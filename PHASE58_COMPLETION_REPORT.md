# Phase 58 — Customer Follow-up & Quotation-to-Order Automation

## Actual files and modules changed

**New (nothing existing was rewritten; every Phase 58 file is additive):**

Backend — `agent_core/quotation_followup/` package:
- `__init__.py`
- `quotation_source.py` — read-only accessor to `data/quotations/quote_log.json`
- `quotation_status_store.py` — status overlay (PENDING/ACCEPTED/REJECTED/EXPIRED/CONVERTED), append-only history
- `followup_task_store.py` — follow-up task store (PENDING/COMPLETED/POSTPONED/CANCELLED), append-only history
- `followup_config_store.py` — MD-only configuration (validity days, warning window, auto-task toggle)
- `internal_notifications.py` — pushes into the existing `cross_desk_notifications.json`, with dedup
- `conversion_service.py` — quotation → order status transition (no order entity is created)
- `followup_engine.py` — dashboard bucket computation + the one automatic transition (expiry sweep)
- `report_date.py` — `today_ist()` (fixed UTC+5:30 offset, matches the convention used elsewhere)

FastAPI layer:
- `fastapi_service/services/quotation_followup_service.py`
- `fastapi_service/routers/quotation_followup.py`
- `fastapi_service/main.py` — added the one import + one `include_router` line

Express layer:
- `server/src/routes/quotationFollowup.routes.ts`
- `server/src/services/quotationFollowupScheduler.ts`
- `server/src/app.ts` — added the one import + one `app.use` line
- `server/src/index.ts` — added the scheduler start call inside the existing scheduler-lock block

Frontend:
- `next-app/types/quotation-followup.ts`
- `next-app/lib/api/quotation-followup.ts`
- `next-app/hooks/use-quotation-followup.ts`
- `next-app/app/(dashboard)/quotation-followup/page.tsx`
- `next-app/components/layout/nav-config.ts` — added one nav entry ("Customer Follow-up", `md`/`desk1`/`desk2`)

Tests:
- `tests/test_phase58_quotation_followup.py` — 45 tests
- `server/tests/routes.quotationFollowup.test.ts` — 13 tests
- `server/tests/services.quotationFollowupScheduler.test.ts` — 6 tests
- `next-app/tests/quotation-followup-page.test.tsx` — 11 tests

No file belonging to an earlier phase was modified except the four one-line wiring edits listed above (`main.py`, `app.ts`, `index.ts`, `nav-config.ts`).

## Reused existing infrastructure

- **Quotation source of truth**: `quote_log.json` via `fastapi_service/routers/quotation.py`'s own loading convention — read-only, never duplicated or edited.
- **Customer identity/history**: `agent_core.customer_history.context.build_customer_context()` and `keys.compute_customer_key()`, used as-is to compose quotation-detail responses.
- **Cross-desk notifications**: the exact `data/cross_desk_notifications.json` schema and write path used by `tender.py`'s `_add_cross_notif`, and the same read/mark-read endpoints in `alerts.py` — internal notifications from this phase appear in the same notification bell every desk already uses.
- **RBAC**: the same `requireRole()` Express middleware and `role` string convention (`md`/`desk1`/`desk2`/`desk3`/`desk4`) used everywhere else in the app.
- **Kill Switch**: `agent_core.operations.kill_switch.get_kill_switch().is_active` is checked first, before any automated sweep action — matching how every other automation in this codebase gates itself.
- **Scheduler pattern**: isolated file, own `started` flag, own status object, own `runXNow()`, started only inside the existing `acquireSchedulerLock()` block in `index.ts` — identical shape to the five other schedulers already running (daily alerts, snapshots, alert observation, Tally ingestion, data ingestion, daily reporting).
- **RequireRole / auth-guard, SectionSkeleton / ErrorState / EmptyState, Card/Badge/Button/Dialog UI primitives, React Query hook pattern** — all reused unmodified from the existing design system and data-fetching conventions.
- **Overlay-store pattern** (Phase 51/57 precedent): rather than editing `quote_log.json` to add a status field, a separate foreign-keyed JSON store was built, exactly as Phase 51 did for AI outcome capture and Phase 57 did for opening balances.

## Implemented capabilities

1. **Follow-up dashboard** — real quotation buckets: pending, nearing-expiry, expired-unresolved, no-follow-up-recorded, accepted-awaiting-conversion. Computed from real `quote_log.json` rows plus the status overlay; duplicate quotations (same client+date, reusing `quotation.py`'s own dedup grouping) are excluded and the count is reported, never silently dropped.
2. **Quotation status tracking** — PENDING (default, honest "sent, no outcome yet" state — never a fabricated "Draft," since no draft-save step exists in this codebase), ACCEPTED, REJECTED, EXPIRED (system-set, never overwrites a human decision), CONVERTED (system-set only, via the conversion service).
3. **Follow-up tasks** — assigned employee, due date, priority, reason, notes, PENDING/COMPLETED/POSTPONED/CANCELLED lifecycle, full append-only audit history. `append_note` vs. full `notes` replacement is distinguished explicitly.
4. **Quotation-to-order conversion** — records a real `order_reference` string against a quotation and marks it CONVERTED. **No order entity is created** — there is no order-creation API anywhere in this codebase, and the service docstring states this explicitly rather than fabricating one.
5. **Customer follow-up intelligence** — the quotation-detail endpoint composes real customer history (last interaction, invoice/tender counts, source records) via the existing customer-identity system. It states facts, never predicts intent or promises conversion.
6. **Automation** — an hourly sweep (same code path whether triggered by the scheduler or by an MD's manual "Run Sweep Now") that (a) expires stale quotations past their validity window, idempotently and only if not already ACCEPTED/REJECTED/CONVERTED, and (b) optionally (MD-configurable, **off by default**) creates an internal follow-up task for quotations still pending past a configurable threshold. Every automated action pushes an **internal** cross-desk notification only.
7. **Safety defaults**: automatic task creation defaults to `false`; the Kill Switch is checked before every sweep and skips with a stated reason (never silently proceeds, never reports false success); no code path anywhere in this phase can send an external (customer-facing) email or WhatsApp message — `EXTERNAL_MESSAGES` remains structurally forbidden in the existing `SafeActionExecutor`, and this phase never attempts to route around that.
8. **UI** — a role-gated page (`md`/`desk1`/`desk2`) with dashboard buckets, a quotation detail dialog (status change, conversion, task creation, customer context), a task list with complete/postpone actions, and an MD-only sweep/configuration panel. Integrated into the existing nav and design system.

## Tests and validation results

| Suite | Result |
|---|---|
| `tests/test_phase58_quotation_followup.py` | **45/45 passed** |
| `server/tests/routes.quotationFollowup.test.ts` | **13/13 passed** |
| `server/tests/services.quotationFollowupScheduler.test.ts` | **6/6 passed** |
| `next-app/tests/quotation-followup-page.test.tsx` (new) | **11/11 passed** |
| Full frontend suite (`vitest run --no-file-parallelism`) | **616/616 passed** (605 prior baseline + 11 new — zero regressions) |
| Full Express suite (`vitest run --no-file-parallelism`) | **234/234 passed** (parallel run showed 2 transient timeouts in `app.integration.test.ts`/`app.cors.test.ts` that reproduce identically on `main` with no Phase 58 changes involved — confirmed pre-existing resource-contention flakiness, not a regression, by running those two files alone (21/21 passed) and the full suite serially (234/234 passed)) |
| `npx tsc --noEmit` (Next.js) | clean |
| `npx tsc -p .` (Express) | clean, `dist/routes/quotationFollowup.routes.js` and `dist/services/quotationFollowupScheduler.js` confirmed emitted |
| `npx eslint .` (Next.js) | clean |
| `npm run build` (Next.js production build) | succeeded; `/quotation-followup` appears as a static route (56/56 pages generated) |

Backend Python test coverage includes: status handling, expiry detection, task creation/assignment, duplicate prevention, conversion (including the no-fake-order guarantee), customer identity/permissions, audit history, Kill Switch behavior, and stale/missing-data handling.

## Live verification (this session)

All three services were restarted in production mode with Phase 58 code loaded (`uvicorn main:app` from `fastapi_service/`, `node dist/index.js`, `next start`) and confirmed listening. Express startup log shows: `Quotation follow-up scheduler started: hourly expiry/task sweep — isolated from other schedulers`, alongside the five pre-existing schedulers, unaffected.

Live HTTP checks against the running Express API, using real short-lived JWTs minted via `signAccessToken()` (never a password reset):
- `GET /api/quotation-followup/dashboard` as `md` → 200, real data: **27 active quotations, 1 duplicate excluded**, real expired-unresolved entries (e.g. `Demo Customer 40`, quote `Q-01/04/2026`, 151 days past its implied 30-day validity).
- `GET /api/quotation-followup/dashboard` as `desk4` → **403** (RBAC enforced live, not just in tests).
- `POST /api/quotation-followup/sweep` as `desk4` → **403** (md-only gate enforced live).
- `GET /api/quotation-followup/config` as `md` → 200, real defaults, `auto_task_creation_enabled: false`.
- `GET /api/quotation-followup/tasks` as `md` → 200, `{"tasks":[]}` (none created).
- `GET /api/quotation-followup/quotations/001` as `md` → 200, real quotation + real composed customer context (Demo Customer 39: 2 invoices, 1 tender, known since 2024-07-11).

Live verification was deliberately limited to **read-only (GET) endpoints**. Earlier in this phase, an exploratory manual call to `sweep_now()` against the real unmocked store wrote 27 real notification entries into the live `data/cross_desk_notifications.json` — that was cleaned up (`[]` restored) and is not repeated here; the mutating paths (status change, conversion, task creation, sweep-with-effect) are exercised only against isolated/mocked stores in the 64 automated tests above, never against production data in this session.

Confirmed after live checks: `data/cross_desk_notifications.json` is still `[]` (untouched), `data/quotation_followup/` does not exist (no store files were created by the read-only checks), and `data/quotations/quote_log.json` hash was captured and is unmodified (Phase 58 never writes to it).

No live verification of the Next.js UI pages was performed in-browser this session (no test credentials were available to authenticate through the login flow); the page route itself was confirmed reachable (`GET /quotation-followup` → 200) and its behavior is covered by the 11 React Testing Library tests above, which exercise real rendering, RBAC-gated sections, and real API-call wiring against a real DOM.

## Permission and safety behavior

- RBAC: dashboard/tasks/status/convert/config-read are `md`/`desk1`/`desk2`; `/sweep` and config-write are `md`-only — enforced at the Express middleware layer (never trusts `role`/`username` from the request body) and independently re-checked in the FastAPI service layer.
- Kill Switch: checked first in `sweep_now()`; when active, the sweep returns `{"status": "skipped", "reason": "Automation kill switch is active."}` rather than silently no-op'ing or reporting success.
- No customer-facing communication exists anywhere in this phase's code. `push_internal_notification()` only ever writes to the internal cross-desk notification store. The `SafeActionExecutor`'s `FORBIDDEN_ACTION_TYPES` (which includes `EXTERNAL_MESSAGES`) was read and confirmed as the reason external messaging is out of scope for automation — this phase does not attempt to work around it.
- `mark_expired_by_system()` and the sweep never overwrite a human-recorded ACCEPTED/REJECTED/CONVERTED status.
- Auto-task-creation defaults to `false` and is MD-configurable only.

## Limitations or missing APIs

- **No order-creation API exists in this codebase.** "Convert to order" is implemented as exactly what is real: a status transition to CONVERTED plus an audit record carrying a human-supplied `order_reference` string. No Order entity, pricing, or tax logic is fabricated.
- **No "Draft" or "Submitted" quotation status exists in the source data** (`quote_log.json` has no such field, and `quotation.py`'s own `intelligence_summary()` confirms Draft is `DATA_NOT_AVAILABLE`). Every quotation is treated as already-sent and defaults to PENDING.
- **No explicit validity/expiry date field exists.** Expiry is computed as `quote_date + validity_days` (default 30, MD-configurable), matching the standing boilerplate terms text. This is stated to the user as a computed value, not read from authoritative data.
- **External (customer-facing) email/WhatsApp follow-up was intentionally not built.** It is structurally forbidden by the existing `SafeActionExecutor` (`EXTERNAL_MESSAGES` in `FORBIDDEN_ACTION_TYPES`), and the brief itself required this. Only internal notifications and tasks are automated.

## Implemented vs. tested vs. live-verified

| Capability | Implemented | Tested (automated) | Live-verified (this session) |
|---|---|---|---|
| Dashboard buckets, dedup exclusion | ✅ | ✅ (45 Python + 11 frontend) | ✅ (real data: 27 active, 1 excluded) |
| Status change (PENDING/ACCEPTED/REJECTED) | ✅ | ✅ | not live-tested (mutating; covered by automated tests only) |
| Expiry detection / sweep | ✅ | ✅ | ✅ (read-only: dashboard reflects real computed EXPIRED status) |
| Task creation/assignment/lifecycle | ✅ | ✅ | not live-tested (mutating; covered by automated tests only) |
| Conversion (status-only, no fake order) | ✅ | ✅ | not live-tested (mutating; covered by automated tests only) |
| Customer context composition | ✅ | ✅ | ✅ (real Demo Customer 39 data returned) |
| Internal notifications + dedup | ✅ | ✅ | not live-tested (mutating; would require a real sweep run) |
| RBAC (md/desk1/desk2, md-only sweep/config) | ✅ | ✅ | ✅ (403 confirmed live for desk4 on both dashboard and sweep) |
| Kill Switch gating | ✅ | ✅ | not live-tested (would require flipping the real Kill Switch) |
| Config read/write, safety defaults | ✅ | ✅ | ✅ (GET only; defaults confirmed live) |
| Frontend page (buckets, dialogs, RBAC-gated sections, no external-send controls) | ✅ | ✅ (11 RTL tests) | route reachability only (200); full in-browser walkthrough not performed (no login credentials available) |
| External customer messaging | **not implemented** (out of scope by design) | n/a | n/a |
