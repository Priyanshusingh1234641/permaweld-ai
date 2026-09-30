# Smart Features Phase 1 — Test Report

## Backend (Python)

**New test file:** `tests/test_smart_phase1_daily_summary.py` — 11 tests, all passing.

| Test | What it proves |
|---|---|
| `test_non_md_role_is_rejected` | desk1–desk4 all get HTTP 403 from `daily_summary()` |
| `test_outstanding_total_matches_authoritative_source_exactly` | Composed outstanding total equals `smart_accounts.calculate_outstanding_analysis()` exactly, live, against real data |
| `test_response_is_json_serializable` | Full response survives `jsonable_encoder` + `json.dumps` (guards the same numpy-serialization class of bug `outstanding_agent.py` already had to fix once) |
| `test_business_monitoring_never_asked_for_redundant_outstanding_or_inventory_signals` | Structural guard against the fifth outstanding-figure risk documented in `DAILY_INTELLIGENCE_DATA_AUTHORITY_REPORT.md` |
| `test_trend_analysis_is_honestly_unavailable_not_fabricated` | "Change since yesterday" is `DATA_NOT_AVAILABLE`, not a fabricated number |
| `test_briefing_sections_present_and_traceable` | All 5 briefing sections exist and the briefing self-identifies as non-generative |
| `test_stock_value_freshness_label_is_scoped_to_sqlite_not_live_excel` | The freshness field name/scope correction is present |
| `test_unavailable_when_no_date_column` | `compute_most_recent_sales_day` returns `DATA_NOT_AVAILABLE` on malformed input, never a fabricated 0 |
| `test_labels_a_non_today_max_date_honestly` | Stale-data path: correct date, `is_today: false`, correct revenue/count, explanatory note present |
| `test_missing_data_renders_as_data_not_available_not_a_default_number` | `build_daily_briefing` never defaults to 0/empty silently |
| `test_every_briefing_number_traces_to_input_data` | Anti-fabrication guarantee: a distinctive real number placed in the input appears verbatim in the output text |

**Full existing suite regression check:**
```
python -m unittest discover -s tests -p "test_*.py"
Ran 342 tests in 130.554s
OK
```
(331 pre-existing + 11 new; zero failures, zero errors.)

## Frontend (Vitest + React Testing Library)

**New test file:** `next-app/tests/daily-business-intelligence.test.tsx` — 8 tests, all passing.

| Test | What it proves |
|---|---|
| Loading skeleton shown before data resolves | No fabricated metric values render while the request is pending |
| Error state with retry | A rejected fetch shows `ErrorState` and a working retry button, not a crash |
| Authoritative outstanding total renders | The real number appears on screen once data resolves |
| "Most Recent Sales" label used for a non-today date | The honesty rule from §4 of the Data Authority Report is enforced in the UI, not just the API |
| "Today's Sales" label used for a same-day date | The positive case of the same rule |
| REAL vs STALE badges rendered distinctly | The live stock/sales/outstanding figures and the stale stock-value freshness warning are never conflated visually |
| "Change since yesterday: DATA NOT AVAILABLE" rendered | The dashboard never implies a trend that doesn't exist |
| Briefing self-identifies as non-generative | UI never implies an LLM wrote the briefing |

**Full existing suite regression check:**
```
npx vitest run
Test Files  22 passed (22)
     Tests  142 passed (142)
```
(134 pre-existing + 8 new; zero failures.)

## Static checks

```
npx tsc --noEmit         → no errors
npx eslint .              → no errors (after fixing 2 no-explicit-any findings in the new types/daily-summary.ts, corrected to `unknown`)
npm run build             → succeeded, still exactly 43 routes (no new route added — this feature lives inside the existing /dashboard page)
```

## Live verification performed

1. **Direct Python call** of the real `daily_summary()` route handler against 100% real, live data sources (Excel sales register, Excel stock workbook, `smart_accounts.py`'s outstanding pipeline, `agent_core.operations.automation_status`). Confirmed correct real values and full JSON-serializability.
2. **Real HTTP request to the actual running FastAPI process** (restarted for this phase so it serves the new code, then hit directly on port 8000 with the correct `x-internal-secret`, bypassing nothing): returned the same real, correct data (`outstanding total: 17534732.53`, real stock/sales figures) — confirming the change is live in the actual running server, not only in an ad-hoc script.
3. **Real HTTP request through Express** without an auth token: `401`, confirming `requireAuth` is correctly wired on the new `/api/agent-core-test/daily-summary` route.
4. **Full regression suites, typecheck, lint, and production build** as listed above.

**Known verification gap, disclosed rather than worked around:** full end-to-end verification through Express with a real, authenticated `md`-role JWT was **not** performed. `users.json` stores bcrypt-hashed passwords with no recoverable plaintext, and guessing or resetting the `md` user's real password was correctly out of scope (this mirrors the desk1–desk4 live-login limitation already accepted in Batches 3–6 — "Do not reset or modify any real user credentials"). The Express-layer auth/role gate was instead verified by code review (it is byte-for-byte the same `requireRole("md")` + `req.user!.role` forwarding pattern every sibling route in `agentCoreTest.routes.ts` already uses, all of which have been live-verified in prior batches) plus the live 401-without-token check above.

## Bugs discovered

None that required a business-logic fix. See `DAILY_INTELLIGENCE_DATA_AUTHORITY_REPORT.md` §2 for a stale-but-harmless code comment found (describes a bug that was already fixed in Phase 2.5; the two code paths it discusses currently agree exactly) — documented, not modified, per the "do not silently modify business logic" rule, since there was no incorrect behavior to fix.
