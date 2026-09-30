# Phase 15 — Known Limitations

## Product decisions still needed (not implemented, by design)

1. **Total Outstanding dual calculation path (CRITICAL).** Main Dashboard's `/api/overview` and Command Center's `/api/outstanding-intelligence` compute "Total Outstanding" via two different code paths (`smart_accounts.load_outstanding()` vs. the authoritative `agent_core.outstanding_intelligence` service). Verified by direct source inspection this phase. Fixing this means changing which backend endpoint the Main Dashboard calls — a business-calculation-adjacent change explicitly out of Phase 15's "audit, don't invent business logic" scope. See `PHASE15_DASHBOARD_UX_AUDIT.md`. **Recommended as the top Phase 16 candidate.**
2. **"Daily Briefing" naming collision.** Three real UI surfaces share the literal label "Daily Briefing" — two show identical deterministic data (Main Dashboard, Command Center), one shows genuinely different LLM-generated content (`/daily-intelligence`). Two concrete rename options are proposed in `PHASE15_SMART_FEATURE_CONSOLIDATION.md`. The code change itself is trivial (a JSX string); which label goes where is a product decision this audit should not make unilaterally.

## Minor, documented, not fixed this phase

3. **`SUGGESTED_COMMANDS`'s reactive-only suggestion list remains role-blind.** The new `VoiceHelp` panel (proactive, role-aware) is now the primary "what can I say" surface, but the older static 5-item list shown after a failed voice command (`VoiceTranscript`) still shows the same 5 hardcoded phrases to every role. Not converted this phase to avoid a drive-by change to a file with its own existing, exact-list-asserting test suite (`tests/voice-command-matcher.test.ts`). Low risk (a user who fails a command now also sees the correct role-aware list elsewhere in the same dialog), but worth a deliberate follow-up.
4. **Sidebar has no responsive/mobile-adaptive design at the code level.** No `sm:`/`md:`/`lg:` breakpoint classes or viewport-detection logic exist in `sidebar.tsx`/`topbar.tsx` — only a manual, user-triggered collapse toggle. This is a code-level finding, not a visual one (see next section).

## Testing gaps

5. **No live browser/visual/responsive testing was performed.** No browser session was available in this environment. `PHASE15_USER_JOURNEY_ISSUE_MATRIX.md`'s Part 9 section is explicitly built from code inspection only (grepping for responsive classes, viewport-detection hooks, and horizontal-scroll containers) and is clearly labeled as such — this is stated plainly per the phase's own instruction rather than fabricating a visual verification that didn't happen. A real desktop/tablet/mobile pass on the Sidebar, Command Center, and one data-heavy table page is recommended before treating the Sidebar finding above as confirmed.
6. **Live backend verification covered 2 representative role/route pairs, not all 44.** Chosen to exercise one md-only gate and one accounts-only gate; sufficient to confirm this phase's frontend-only changes didn't affect backend enforcement (no Express/FastAPI file was touched), but not an exhaustive live re-check of every route — that already exists as static test coverage instead (`tests/nav-config.test.ts`, `tests/role-home.test.ts`, and each page's own pre-existing permission tests).

## Environment note (not a code issue)

7. **This project's Python tests run via `python -m unittest discover`, not `pytest`** — `pytest` is not installed in the project's `.venv` and is not listed in `requirements.txt`. This was confirmed this phase (an initial `pytest` invocation failed with `ModuleNotFoundError`) and worked around by using the same `unittest` invocation the test files' own docstrings document (e.g. `tests/test_smart_phase9_alert_lifecycle.py`'s header comment). Not a regression — this project has evidently always used `unittest`, not `pytest`; noting it here only so a future phase doesn't waste time on the same `pytest`-not-found dead end.

## What is explicitly NOT a limitation (verified this phase)

- Role/route/nav correspondence: zero orphaned routes, zero broken nav links, zero duplicate nav entries, zero unauthorized-role exposure found across all 50 routes (`PHASE15_ROUTE_COMPLETENESS_MATRIX.md`).
- Backend authorization: unaffected by this phase's frontend-only changes, live-confirmed via real 401/403/200 checks.
- State handling (loading/error/empty/freshness labeling): Category A (consistent) everywhere audited — no user-confusing state-handling bug found needing an automatic fix.
