# Phase 17 — Known Limitations

## Testing gaps

1. **No real browser/visual testing was possible this phase.** `mcp__claude-in-chrome__tabs_context_mcp` reported the extension is not connected — checked independently at the start of Part 3, same result as Phase 16. `PHASE17_RESPONSIVE_TEST_REPORT.md` contains code-level findings only, explicitly labeled NOT VERIFIED where visual confirmation would be needed. This is now the third consecutive phase this exact limitation has recurred (Phase 15, 16, 17) — a real browser connection is the single biggest unblock for future UX work.
2. **The Sidebar's mobile usability remains unconfirmed** — neither "objectively broken" nor "confirmed fine." The code-level structural audit (`PHASE17_RESPONSIVE_TEST_REPORT.md`, Part 4) rules out page-level horizontal overflow and content-overlap by construction, but cannot determine whether a 256px-wide sidebar at phone width is a genuinely poor experience. No code change was made, correctly, given this uncertainty.
3. **No live HTTP re-verification was performed this phase** — deliberately, not by oversight. Every change is frontend-only (UI text, dead-code removal); no Express/FastAPI/role file was touched. The one page whose role-gated content changed appearance has its gate covered by a new automated test instead. See `PHASE17_TEST_REPORT.md` for the explicit reasoning.

## Documented, not fixed (out of scope by design)

4. **Sidebar collapse state is not persisted** across page loads (`stores/ui-store.ts`'s `sidebarCollapsed` always starts `false`). Noted as a minor observation, not a defect — fixing it would be an unrequested feature addition (persistence), not a bug fix.
5. **No breadcrumb navigation exists anywhere in the app.** Confirmed via full-project grep. This is a consistent absence, not an inconsistency between pages, and adding one would be new UI, out of this phase's "only fix objectively broken/inconsistent things" scope.

## Carried forward from Phase 16 (now resolved this phase)

6. The "Daily Briefing" naming collision, open since Phase 15/16, is now resolved for the one surface where it was genuinely confusing. Not carried forward further.

## What is explicitly NOT a limitation (verified this phase)

- The Daily Briefing rename is complete and consistent — no partial renaming was left (verified via full-project grep after the change).
- `SUGGESTED_COMMANDS`'s removal did not affect `VOICE_INTENTS`, `checkVoicePermission`, role-aware suggestions, or blocked-command exclusion — each independently re-verified via the existing and new test suites.
- The "Data Not Available" casing fix is complete — a full grep after the change found zero remaining lowercase occurrences anywhere in `next-app`.
- No role permission was weakened; no new permission system was introduced; the one role gate touched by a visible-label change (`/daily-intelligence`) is directly covered by a new test.
- No financial calculation was touched. No customer-matching logic was touched. Outstanding authority, Stock REAL/STALE separation, and Quotation server-side calculation are all unaffected by construction (no backend file was modified this phase).
- `web/` and Git remain untouched.
