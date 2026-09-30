# Smart Features Phase 7 — Implementation Report

## 1. What was built

Entirely within `next-app/` (no backend file created or modified):

- **MD Daily Command Center** (`app/(dashboard)/command-center/page.tsx`, route `/command-center`, md-only) — a single-page daily briefing composing Sales, Outstanding, Stock, Quotation, Historical Snapshot comparison, and Agent Core monitoring, per Part 1/4's 8-section structure. See `MANAGEMENT_COMMAND_CENTER_ARCHITECTURE.md`.
- **Smart Alert Center** (`app/(dashboard)/alert-center/page.tsx`, route `/alert-center`, open to every real role, internally scoped per role) — aggregates real alerts from Outstanding Intelligence, Smart Stock Intelligence, Smart Quotation Intelligence, Agent Core monitoring, and data-source-discrepancy flags into one deduplicated, severity-grouped view. See `SMART_ALERT_CENTER_RULES.md`.
- **Shared alert domain logic** (`lib/domain/alert-center.ts`) — `buildUnifiedAlerts`, `dedupeAlerts`, `groupAlertsBySeverity`, `buildAlertCenterSpokenSummary`, and the five source-specific normalizers. Used identically by both new pages and by voice.
- **Shared alert UI** (`components/alerts/alert-list.tsx` — `AlertCard`, `AlertList`).
- **New type** `types/alerts.ts` (`UnifiedAlert`, `AlertCategory`, `AlertSeverity`).
- **Voice integration** (Part 9) — two new deterministic intents (`command_center`, `critical_issues`) and two new trigger phrases on existing intents (`outstanding summary` on `outstanding`; `show today's business status` on `daily_summary`), plus a new role-scoped multi-source fetch (`fetchCriticalIssuesResponse` in `hooks/use-voice-commands.ts`) that speaks a short severity-count summary via `buildAlertCenterSpokenSummary` before navigating to `/alert-center`.
- **Navigation** — two new entries in `components/layout/nav-config.ts` ("Command Center" under Overview, "Alert Center" under AI & Automation).

## 2. Real data sources used (no new backend endpoint)

Every section reuses an already-existing, already-authoritative endpoint through the exact same query key its own dedicated page/hook already uses — see `SMART_PHASE7_ARCHITECTURE_AUDIT.md` §2 and `SMART_PHASE7_DATA_AUTHORITY_REPORT.md` for the full mapping. No new FastAPI router, no new Express route, and no new agent were added. This was a considered architectural decision (§5 of the audit), not an oversight.

## 3. Data Authority decisions

See `SMART_PHASE7_DATA_AUTHORITY_REPORT.md` in full. Summary: the authoritative OutstandingAgent figure is used everywhere outstanding is shown; the known non-authoritative Forecasting SQLite figure (~₹2.45 crore) is never fetched or displayed anywhere in this phase's code (verified by test assertion, not just by inspection); the existing live-vs-stale stock distinction is preserved verbatim; the existing `hasDataSourceDiscrepancy()` check is reused as-is rather than building a new discrepancy detector; no extra source (`forecasting_agent`) is ever fetched proactively to manufacture a warning.

## 4. Alert system behavior

Five categories (outstanding, stock, quotation, automation, data_quality), each mapped to a common `UnifiedAlert` shape with a deterministic id, severity, source, timestamp, freshness label, explanation, and a fixed recommended-action string. Severity is copied verbatim from the two categories that already have one (outstanding, stock); derived from a real existing boolean (`recoverable`) for automation failures; derived from the approval's own real `risk_level` for discrepancy flags; and a small, fully-disclosed fixed constant only for quotation-duplicate groups and circuit-breaker state (never a computed financial-risk formula). See `SMART_ALERT_CENTER_RULES.md`.

## 5. Alert deduplication behavior

Deterministic id = `${category}:${type}:${source}` (mirrors, without importing, `agent_core/automation/event_deduplication.py`'s fingerprint concept). No persisted alert store was added; `dedupeAlerts()` collapses same-id entries within one aggregation pass, and the same recurring real condition always produces the same id across independent fetches, so it can never spawn unlimited duplicate entries. See `ALERT_DEDUPLICATION_RULES.md`.

## 6. Role-based access behavior

Reuses `lib/domain/roles.ts`'s existing `ACCOUNTS_ROLES`/`STOCK_ROLES`/`QUOTATION_ROLES` arrays exactly (the same ones every other Phase 1–6 page and voice intent already use). The Alert Center page checks role membership **before** issuing each category's fetch (via TanStack Query's `enabled` option) — a desk role's browser never even requests a category it isn't authorized for. Automation/data-quality (Agent Core monitoring, discrepancy flags) are md-only, mirroring the real backend's `requireRole("md")`-only gate on `agent-core/operations/*` and `agent-core/approvals/*` (confirmed in the architecture audit). No new role, and no new permission concept, was created.

## 7. Voice integration

`command_center` (md-only) and `critical_issues` (open to every role, page-internally scoped) are new deterministic intents in `lib/voice/command-intents.ts`, matched by the same unmodified longest-match-wins algorithm Phase 6 built (`lib/voice/command-matcher.ts` — not touched). "Show critical issues" fetches only the categories the speaker's own real role already permits (identical gating to the Alert Center page, implemented once and reused conceptually, not duplicated as a second permission system) and speaks a short severity-count summary, never the full alert list. Existing Phase 6 tests (`tests/voice-command-matcher.test.ts`, `tests/voice-permissions.test.ts`) were extended, not replaced, and all previously-passing assertions still pass unmodified.

## 8. Bugs found and fixed

One: `hooks/use-voice-commands.ts`'s `handleTranscript` callback tripped the React Compiler's `preserve-manual-memoization` rule after a second `user?.role` access was added (inferred dependency `user` vs. the manually specified `user?.role`, a "less specific" mismatch). Fixed by hoisting a single `role = useAuthStore((s) => s.user?.role)` selector at the top of the hook and referencing `role` everywhere instead of re-deriving `user?.role` per call site — smaller, clearer, and resolved the lint error with no behavior change. No other bug was found in Phase 1–6 code during this audit; nothing in Phase 1–6 was modified beyond this hook.

Separately (not a bug, a finding): a **legacy, non-authoritative** `GET /alerts` endpoint (Express `alerts.routes.ts` → FastAPI `alerts.py`) was discovered during the audit — it bypasses OutstandingAgent/Smart Stock Intelligence, reads raw dataframes directly, and has no role/desk filtering. It is **not used anywhere in Phase 7** and was **not modified** (out of this phase's scope; flagged for a future phase — see `PHASE7_KNOWN_LIMITATIONS.md`).

## 9. Tests passed

- `next-app` suite: **36 files / 309 tests, all passing** (33 files/276 tests were the pre-existing Phase 1-6 baseline, unmodified and still passing; 3 new files/33 new tests added this phase: `tests/alert-center.test.ts` (16), `tests/command-center-page.test.tsx` (7), `tests/alert-center-page.test.tsx` (6); plus 4 new assertions added inside the existing `tests/voice-command-matcher.test.ts`/`tests/voice-permissions.test.ts` files).
- `npx tsc --noEmit` — clean.
- `npx eslint .` — clean (after the one fix in §8).
- `npm run build` — succeeds; 47 routes generate (45 pre-existing + `/command-center` + `/alert-center`).
- Existing backend Python suite (`python -m unittest discover -s tests`, run from repo root): **435 tests, OK** — zero backend files were touched this phase, so this is a pure regression confirmation, not a test of new code.

See `SMART_PHASE7_TEST_REPORT.md` for the full breakdown.

## 10. Live verification completed

FastAPI (`:8000`) and Express (`:4000`) were started fresh for this session, verified, and cleanly stopped (see `SMART_PHASE7_TEST_REPORT.md` §Live Verification for the exact commands/results and the port/process cleanup confirmation). No credentials were available or guessed; no authenticated round trip was performed — matching Phase 6's own documented limitation exactly.

## 11. Known limitations

See `PHASE7_KNOWN_LIMITATIONS.md`.

## 12. Files created

```
next-app/types/alerts.ts
next-app/lib/domain/alert-center.ts
next-app/components/alerts/alert-list.tsx
next-app/app/(dashboard)/command-center/page.tsx
next-app/app/(dashboard)/alert-center/page.tsx
next-app/tests/alert-center.test.ts
next-app/tests/command-center-page.test.tsx
next-app/tests/alert-center-page.test.tsx
SMART_PHASE7_ARCHITECTURE_AUDIT.md
SMART_PHASE7_IMPLEMENTATION_REPORT.md
MANAGEMENT_COMMAND_CENTER_ARCHITECTURE.md
SMART_ALERT_CENTER_RULES.md
ALERT_DEDUPLICATION_RULES.md
SMART_PHASE7_DATA_AUTHORITY_REPORT.md
SMART_PHASE7_TEST_REPORT.md
PHASE7_KNOWN_LIMITATIONS.md
```

## 13. Files modified

```
next-app/components/layout/nav-config.ts   (+2 nav items, +2 icon imports)
next-app/lib/voice/command-intents.ts      (+2 intents, +2 trigger phrases on existing intents)
next-app/hooks/use-voice-commands.ts       (critical_issues handling; user→role refactor, see §8)
next-app/tests/voice-command-matcher.test.ts  (+2 test cases)
next-app/tests/voice-permissions.test.ts      (+2 test cases)
```

No file under `server/`, `fastapi_service/`, or `agent_core/` was modified. No file under `web/` was read, opened, or modified.

## 14. `web/` confirmation

`git status --porcelain -- web` and `git diff --stat -- web` were run both before and after this phase's work: `web/` shows only as an untracked directory (`??`), with zero diff. Untouched.

## 15. Recommended scope for Smart Features Phase 8

1. **Retire or gate the legacy `/alerts` endpoint** discovered in §8 — either remove it (if genuinely unused by any remaining frontend) or add the same role/desk filtering every other domain endpoint already has, so it can never be mistaken for an authoritative alert source.
2. **Persisted alert acknowledgement** (optional, needs a business-rule decision first): today every alert is a live, always-current reflection of source data with no "seen"/"dismissed" state. If management wants to mark an alert as "being handled" without it disappearing from the underlying source, that would need a genuinely new, small, backend-persisted store — a real scope decision, not something to infer.
3. **Sales-domain alerts**: Sales Intelligence Agent's own findings (`sales_anomalies`, `sales_risk`) were not added to the Alert Center this phase (no existing per-alert shape for them was found in the audit, distinct from the outstanding/stock alert arrays) — worth a dedicated look in Phase 8 if management wants sales anomalies surfaced the same way.
4. **Command Center voice command for individual sections** (e.g. "what changed since yesterday" as its own spoken query) — Phase 7 only added whole-page navigation + a critical-issues summary; a more granular voice query over the comparison data specifically was not requested and was not added.
