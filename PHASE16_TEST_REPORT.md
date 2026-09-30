# Phase 16 — Test Report

## Backend (Python `unittest`, repo root)

```
python -m unittest discover -s tests -p "test_*.py"
Ran 525 tests
OK
```

525/525 — up from the 522-test baseline. +3 new tests, all in `tests/test_phase16_overview_outstanding_fix.py`:
- `test_smart_accounts_load_outstanding_has_no_total_outstanding_column` — locks in the actual root cause (the column is `pending_amount`, never `total_outstanding`).
- `test_overview_total_outstanding_matches_the_authoritative_figure` — asserts `overview.py::_compute_kpis()`'s `total_outstanding` equals `calculate_outstanding_analysis()["total_outstanding"]` exactly (computed live against the real data file each run, never a hardcoded rupee value, so the test stays meaningful as data changes).
- `test_overview_total_outstanding_is_not_a_billing_register_estimate` — guards against silently regressing back to the billing-heuristic fallback in the normal path.

## Frontend (Vitest, `next-app/`)

```
Test Files  49 passed (49)
     Tests  457 passed (457)
```

Up from 452/48 (Phase 15's closing baseline) to 457/49 — the +5 tests / +1 file are `tests/voice-transcript-suggestions.test.tsx` (role-aware failure-state suggestions, blocked-command exclusion, no-role graceful degradation). The full pre-existing suite, including all voice tests (`voice-command-matcher`, `voice-help`, `voice-help-component`, `voice-permissions`, `voice-safety`, `voice-query-responses` — 91 tests total across those 6 files), was re-run and passes unchanged after the `voice-transcript.tsx`/`voice-assistant.tsx` edits.

## Express (Vitest, `server/`)

```
Test Files  11 passed (11)
     Tests  68 passed (68)
```

68/68, unchanged — no Express file was touched this phase.

## Static checks (`next-app/`)

- `npx tsc --noEmit` — clean, zero errors.
- `npx eslint .` (full project) — clean, zero errors/warnings.
- `npm run build` — succeeds; all 50 routes compile and prerender.

## Live verification (real servers, real JWTs, no destructive action)

Minted short-lived (`10m`) JWTs for `md`, `desk1`, and `desk3` test users using the real `JWT_SECRET`. Started fresh Express (port 4000) and FastAPI (port 8000) instances after confirming both ports were free.

| Check | Expected | Actual |
|---|---|---|
| `md` token → `GET /api/overview?year=2026-27` — `total_outstanding` | Rs 1,75,34,732.53 (matches the authoritative figure) | **17534732.53** ✓ |
| `md` token → `GET /api/accounts/outstanding` — `total_outstanding` | Rs 1,75,34,732.53 (same authoritative figure) | **17534732.53** ✓ |
| `desk1` token → `GET /api/admin/users` (md-only) | 403 | 403 |
| `desk3` token → `GET /api/outstanding-intelligence/current` (md/desk3) | 200 | 200 |
| No token → `GET /api/overview` | 401 | 401 |

The first two rows are the direct, real-HTTP-API proof that the Part 1 fix works end-to-end, not just at the Python-function level (which was also verified separately during the audit itself — see `PHASE16_OUTSTANDING_DATA_AUTHORITY_AUDIT.md`). The last three rows confirm this phase's changes had zero effect on backend role authorization. Both server processes were then killed (`taskkill /F /PID ... /T`), ports confirmed free again, and all temporary scripts/logs (JWT-minting script, server logs) deleted. No real email was sent, no user was created, no password was reset, no Tally write occurred, no business record was modified.

## What was NOT tested

- **Visual/responsive/browser testing** — `mcp__claude-in-chrome__tabs_context_mcp` reported "Browser extension is not connected." No viewport or visual verification was performed; see `PHASE16_RESPONSIVE_VISUAL_TEST_REPORT.md`, explicitly labeled VISUAL VERIFICATION NOT AVAILABLE.
- Live verification covered 3 role/route combinations chosen to directly prove the Part 1 fix and re-confirm 2 role gates, not an exhaustive re-check of all 44 authorized routes — unaffected by this phase's changes (no route/role file was touched), and already covered by static test coverage.
