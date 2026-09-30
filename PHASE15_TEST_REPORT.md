# Phase 15 — Test Report

## Frontend (Vitest, `next-app/`)

```
Test Files  48 passed (48)
     Tests  452 passed (452)
```

Up from a pre-Phase-15 baseline of 434 tests / 44 files (itself already inclusive of this phase's earlier work) to 452/48 — the +18 tests / +4 files are all new this phase:

- `tests/sidebar.test.tsx` (4) — role-filtered sidebar rendering.
- `tests/command-bar.test.tsx` (3) — role-filtered Cmd-K search.
- `tests/login-page.test.tsx` (3) — 429-vs-401 message distinction.
- `tests/use-logout.test.ts` (1) — query cache actually clears on logout.
- `tests/voice-help.test.ts` (6) — `getAvailableVoiceIntents()` role-filtering, cross-checked against `checkVoicePermission`.
- `tests/voice-help-component.test.tsx` (4) — `VoiceHelp` panel collapse/expand and role-correctness.
- `tests/root-redirect-page.test.tsx` (7) — every role redirected to its own `ROLE_HOME`, never the md-only `/dashboard` fallback.
- `tests/nav-config.test.ts` — extended in place (+13 tests: per-item `roles` sanity checks, `getVisibleNavGroups` behavior per role).
- `tests/role-home.test.ts` — updated in place (desk3/desk4 assertions now expect `/outstanding`/`/stock`).

The full pre-existing suite (voice, dashboard, command-center, and all other pages) was re-run and passes unchanged — no regression from this phase's changes, including the two Command Center `<Link>` additions (`command-center-page.test.tsx`, 18 tests, verified specifically after that edit) and the `app/page.tsx` → `app/(dashboard)/page.tsx` route move.

## Backend (Python `unittest`, repo root)

```
python -m unittest discover -s tests -p "test_*.py"
Ran 522 tests
OK
```

522/522, unchanged from the established baseline — no Python file was touched this phase (this project uses `unittest`, run via `python -m unittest discover`, not `pytest`, which is not installed in the project's `.venv`).

## Express (Vitest, `server/`)

```
Test Files  11 passed (11)
     Tests  68 passed (68)
```

68/68, unchanged from baseline — no Express file was touched this phase.

## Static checks (`next-app/`)

- `npx tsc --noEmit` — clean, zero errors (re-run after every batch of changes: nav-config, logout consolidation, Command Center links, root-redirect move, voice help panel).
- `npx eslint .` (full project) — clean, zero errors/warnings.
- `npm run build` — succeeds; all 50 routes compile and prerender (`○` static / `ƒ` dynamic exactly as before this phase's route restructuring, including the new `app/(dashboard)/page.tsx` at `/`).

## Live verification (real servers, real JWTs, no destructive action)

Minted short-lived (`10m`) JWTs for `md` and `desk1` test users using the project's real `JWT_SECRET` (never a fabricated one). Started fresh Express (`ts-node src/index.ts`, port 4000) and FastAPI (`uvicorn main:app`, port 8000) instances after confirming both ports were free.

| Check | Expected | Actual |
|---|---|---|
| No token → `/api/admin/users` | 401 | 401 |
| `desk1` token → `/api/admin/users` (md-only) | 403 | 403 |
| `md` token → `/api/admin/users` | 200 | 200 |
| `desk1` token → `/api/sales/years` (SALES_ROLES) | 200 | 200 |
| `desk1` token → `/api/outstanding-intelligence/current` (md/desk3 only) | 403 | 403 |
| `md` token → `/api/outstanding-intelligence/current` | 200 | 200 |

All 6 checks matched expectation exactly — confirms this phase's frontend-only nav/routing changes had zero effect on backend authorization, which remains the real enforcement boundary. Both server processes were then killed (`taskkill /F /PID ... /T`), ports 4000/8000 confirmed free again, and all temporary scripts/logs (JWT-minting script, server logs) deleted. No real email was sent, no user was created, no password was reset, no Tally write occurred, no business record was modified.

## What was NOT tested (see `PHASE15_KNOWN_LIMITATIONS.md` for full detail)

- No live browser/visual/responsive testing — no browser session was available this phase; `PHASE15_USER_JOURNEY_ISSUE_MATRIX.md`'s Part 9 section is explicitly labeled as code-level inference only, not a substitute for real device/viewport testing.
- Live verification covered 2 representative role/route combinations (chosen to exercise both an md-only and an accounts-only gate), not all 44 authorized routes individually — the exhaustive per-route role check already exists as static test coverage (`tests/nav-config.test.ts`, `tests/role-home.test.ts`, plus each page's own pre-existing `RequireRole` test where one exists) and was not re-run live for every route, since no backend authorization code was touched this phase.
