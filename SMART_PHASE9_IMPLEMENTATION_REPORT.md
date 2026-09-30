# Smart Features Phase 9 — Implementation Report

Implements the scope approved in `SMART_PHASE9_ARCHITECTURE_AUDIT.md`, per the user's two explicit decisions: (1) a new scheduled server observation job, not client/page-visit-driven; (2) `data_quality` excluded entirely from persisted lifecycle tracking.

## 1. What was built

- **Part A — Alert Observation Engine**: `agent_core/alerts/alert_observation.py` computes the current real alert set for the 5 approved categories (outstanding, stock, quotation, sales, automation), reusing real agent_core functions directly wherever they already exist, with one small, disclosed, non-financial exception for quotation (see §3).
- **Part B/C — Alert Lifecycle Storage & Behavior**: `agent_core/alerts/alert_lifecycle_store.py` (a new, separate durable JSON store) + `alert_lifecycle_service.py` (role-filtered read, joined with the unmodified Phase 8 acknowledgement store). States: `ACTIVE`/`RESOLVED`, with `REACTIVATED` as a recorded transition event, not a stuck status.
- **Scheduler**: `server/src/services/alertObservationScheduler.ts` — an isolated, hourly `node-cron` job mirroring `snapshotScheduler.ts` exactly, calling FastAPI directly, with no Express route exposing the trigger to any browser client.
- **Part E — Alert History page**: `/alert-history` — Active/Acknowledged/Recently Reactivated/Resolved sections, filters restricted to genuinely stored fields, an honest "History Started On [date]" banner or "currently being collected" day-one state, and an "Observation data incomplete" notice when real gaps are detected.
- **Part F — Command Center**: a new "Historical Intelligence" card — Persistent Issues, Recently Resolved Issues, Reappearing Issues — each showing `DATA NOT AVAILABLE`-equivalent honest text until real history genuinely supports it.
- **Part G — Voice**: one new intent, `alert_history`, covering all 6 of Part G's example phrases, reusing the existing deterministic matcher, permission system, and safety rules verbatim.
- **Part H — Role security**: reuses `ALERT_CATEGORY_ROLES` exactly; explicitly re-verified (not assumed) that `SALES_ROLES` is NOT silently applied to sales alert history.
- **Part I — Legacy `/alerts`**: untouched, confirmed by `git diff` showing zero changes to `fastapi_service/routers/alerts.py`, `server/src/routes/alerts.routes.ts`, or any file in `web/`.

## 2. Legacy `/alerts` endpoint — NO CHANGE (per explicit instruction)

Confirmed still required by `web/` (`Alerts.tsx`, `Sidebar.tsx`) and untouched this phase — same Phase 8 security behavior, same response shape.

## 3. Real data sources used

| Source | Reused via | New this phase? |
|---|---|---|
| OutstandingAgent alerts | `get_current_outstanding_intelligence()` (direct agent_core call) | No — direct reuse |
| Smart Stock Intelligence alerts | `get_current_stock_intelligence()` (direct agent_core call) | No — direct reuse |
| SalesIntelligenceAgent findings + freshness | Direct `sales_intelligence_agent` dispatch (real `AgentDispatcher`) + `most_recent_recorded_day()` | No — direct reuse |
| Agent Core automation status | `get_automation_status()` (direct agent_core call) | No — direct reuse |
| Quotation duplicate grouping | A small, disclosed, read-only duplicate of `quotation.py`'s own grouping rule (structural only — no financial field) | Duplicated by necessity, documented in `ALERT_LIFECYCLE_ARCHITECTURE.md` |
| Phase 8 Acknowledgement Store | `get_acknowledgement_store()` — completely unmodified | No |
| **Alert Lifecycle Store** (new) | `agent_core.alerts.alert_lifecycle_store` | New — metadata only, never business data |

## 4. Sales alert rules

Unchanged from Phase 8 (`SALES_ALERT_RULES.md`) — Phase 9 only adds a scheduled, persisted OBSERVATION of the same real findings/freshness signal, never a new sales calculation.

## 5. Lifecycle behavior

`NEW`/`ACTIVE` on first genuine observation; `last_seen_at` updates on repeat (idempotent, never a duplicate record); `RESOLVED` when a genuine observation confirms absence; `REACTIVATED` (recorded event, then normalizes to `ACTIVE`) when a genuinely resolved alert is observed again. `data_quality` is excluded entirely (Decision 2). Full detail and the "why not force a uniform lifecycle onto every category" reasoning in `ALERT_LIFECYCLE_ARCHITECTURE.md`.

## 6. Scheduler behavior

Hourly, isolated, server-side — keeps building history even when nobody is logged in (Decision 1). Failure in one category never blocks the others; a failed observation call is recorded honestly in the job's own status, never faked as success. Full detail in `ALERT_OBSERVATION_SCHEDULER.md`.

## 7. Data Authority decisions

Unchanged rules re-verified: authoritative OutstandingAgent figure (₹17,534,732.53 in this environment) untouched by Phase 9's read-only observation; the non-authoritative SQLite figure is never read anywhere in the new code; the live-vs-stale stock distinction is preserved (Phase 9 only observes the `alerts[]` array, never the stock value); `quote_log.json` remains quotation's sole source, no discount logic added. Historical records come ONLY from real scheduled observations — confirmed by the `activation_date` mechanism, which cannot be set except by a genuine observation call, and by every unit test's explicit assertion that no record exists before `record_observation()` is actually called.

## 8. Role-based security

Reuses `ALERT_CATEGORY_ROLES` exactly for the new lifecycle endpoints — no new permission concept. Explicitly re-verified the audit's own flagged nuance: desk1 (in `SALES_ROLES` for the unrelated raw Sales page) receives ZERO `sales`-category lifecycle records, both by unit test and live HTTP call. Backend authorization is the actual boundary in every case — verified by 401 (no auth), 403 (wrong role / unrecognized role), 200 (authorized) at the live HTTP level, not merely in unit tests.

## 9. Bugs found and fixed

**One real bug**, found and fixed during this phase's own testing: `alert_observation.py`'s quotation observer initially used a relative path for `quote_log.json`, which would have silently resolved to the wrong (nonexistent) location in the real running service (`cwd=fastapi_service/`, per `package.json`'s `dev:py` script) and always returned zero quotation alerts in production. Fixed to use the same absolute path `quotation.py` itself already uses. See `ALERT_LIFECYCLE_ARCHITECTURE.md` for the full account, including a related, pre-existing (not introduced by this phase) data-directory inconsistency this investigation surfaced.

## 10. Tests passed

- Backend: **489 tests, OK** (463 pre-existing + 26 new, `tests/test_smart_phase9_alert_lifecycle.py`).
- Frontend: **38 files / 376 tests, all passing** (342 pre-existing + 34 new, across 5 files).
- `npx tsc --noEmit` — clean. `npx eslint .` — clean. `npm run build` — succeeds, 48 routes.

See `SMART_PHASE9_TEST_REPORT.md` for the full breakdown.

## 11. Live verification completed

Fresh FastAPI + Express servers: 401/403/200 confirmed for every new endpoint; a real observation cycle triggered twice, proving persistence AND idempotency against this environment's actual live data; role-based category filtering confirmed live for md/desk1/desk4; a real acknowledgement joined correctly into the lifecycle response. Test artifacts (the two new JSON files this created) were removed afterward, restoring day-zero state, since activating the user's real production history was not requested — see `PHASE9_KNOWN_LIMITATIONS.md` §1 and `SMART_PHASE9_TEST_REPORT.md` §Live Verification for the full transcript and reasoning.

## 12. Known limitations

See `PHASE9_KNOWN_LIMITATIONS.md` (9 items).

## 13. Files created

```
Backend:
  agent_core/alerts/alert_observation.py
  agent_core/alerts/alert_lifecycle_store.py
  agent_core/alerts/alert_lifecycle_service.py
  fastapi_service/routers/alert_lifecycle.py
  server/src/services/alertObservationScheduler.ts
  server/src/routes/alertHistory.routes.ts
  tests/test_smart_phase9_alert_lifecycle.py

Frontend:
  next-app/types/alert-lifecycle.ts
  next-app/lib/api/alert-history.ts
  next-app/hooks/use-alert-history.ts
  next-app/lib/domain/alert-lifecycle.ts
  next-app/components/alerts/lifecycle-record-card.tsx
  next-app/app/(dashboard)/alert-history/page.tsx
  next-app/tests/alert-lifecycle.test.ts
  next-app/tests/alert-history-page.test.tsx

Documentation:
  SMART_PHASE9_ARCHITECTURE_AUDIT.md
  SMART_PHASE9_IMPLEMENTATION_REPORT.md
  ALERT_LIFECYCLE_ARCHITECTURE.md
  ALERT_HISTORY_DATA_MODEL.md
  ALERT_OBSERVATION_SCHEDULER.md
  SMART_PHASE9_TEST_REPORT.md
  PHASE9_KNOWN_LIMITATIONS.md
```

## 14. Files modified

```
Backend:
  agent_core/alerts/__init__.py       (+exports for the 3 new modules)
  fastapi_service/main.py             (mount alert_lifecycle router)
  server/src/index.ts                 (mount alertHistory route + start the new scheduler)

Frontend:
  next-app/components/layout/nav-config.ts        (+Alert History nav item)
  next-app/app/(dashboard)/command-center/page.tsx (+Historical Intelligence card)
  next-app/lib/voice/command-intents.ts           (+alert_history intent)
  next-app/hooks/use-voice-commands.ts            (+alert_history case)
  next-app/tests/voice-command-matcher.test.ts    (+2 tests)
  next-app/tests/voice-permissions.test.ts        (+1 test)
  next-app/tests/command-center-page.test.tsx     (+2 tests, +1 mock)
```

No file under `server/src/services/scheduler.ts` (the 3 protected existing jobs), `web/`, quotation calculations, stock calculations, the OutstandingAgent pipeline, or role definitions was modified.

## 15. `web/` confirmation

`git status --porcelain -- web` / `git diff --stat -- web`, checked before and after this phase's work: untracked directory only, zero diff, both times. Filesystem/git-porcelain evidence only — no claim is made about commit-history depth beyond what these commands directly show.
