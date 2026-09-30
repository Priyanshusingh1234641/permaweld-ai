# Phase 18 — Known Limitations

## The recurring, dominant limitation

1. **No real browser/visual testing has been possible across 4 consecutive phases (15, 16, 17, 18).** `mcp__claude-in-chrome__tabs_context_mcp` reports the extension is not connected each time this was checked, independently, at the start of each phase. This is now the single largest blocker to closing out the UX/responsive quality track for this project. Every piece of Sidebar-mobile, Voice-UI-collision, Command-Center-density, and role-aware-visual-correctness work remains stuck at "structurally plausible, not confirmed" until a browser session is available.

## Specifically unverified after this phase

2. **Sidebar mobile usability** — still neither confirmed broken nor confirmed fine. Structurally non-overlapping and always-navigable (re-confirmed this phase), but whether 256px (or 68px collapsed) leaves a usable amount of content width on a 375-430px phone remains unknown.
3. **`VoiceCommandButton`/`VoiceWelcome` bottom-corner collision risk** — a new, specific, code-level finding this phase (opposite corners at desktop width; `VoiceWelcome`'s banner has no viewport-relative width cap and could theoretically extend into the button's corner at narrow widths with a long enough message). Not confirmed as an actual visual problem.
4. **All 5 required viewport widths (1440/1024/768/430/375px) × 9 required pages** — zero rows tested. See `PHASE18_VIEWPORT_TEST_MATRIX.md` for the complete, explicitly-empty matrix.
5. **Role-aware visual correctness** (md/desk1/desk3/desk4, at each viewport) — the *data* (which nav items render) is unit-tested and correct; the *visual presentation* of that data at real viewport widths is not tested.
6. **Command Center density, Alert Center readability, Recommendation Feed usability, and the Outstanding Intelligence table's real-world mobile readability** — all structurally reviewed (see `PHASE18_BROWSER_RESPONSIVE_AUDIT.md`), none visually confirmed.

## What is explicitly NOT a limitation (verified this phase)

- No regression was introduced — impossible by construction, since zero files were changed.
- All 3 test suites (Python, Frontend, Express) plus TypeScript, ESLint, and the production build are confirmed green at the exact same counts as Phase 17's close.
- The one structural claim initially suspected this phase (Outstanding Intelligence table missing an overflow wrapper) was checked against the real file, found to be incorrect, and corrected before being reported — a deliberate self-check exercised specifically because this phase's mandate is "do not invent UI problems without actual browser evidence," which extends to not inventing *code-level* problems without actually reading the code either.
- `web/` and Git remain untouched.

## Recommendation

The next phase with browser access should run exactly the matrix in `PHASE18_VIEWPORT_TEST_MATRIX.md` before any further Sidebar/responsive code is written. Until then, no further "audit-only" phase on this same topic is likely to surface new information — the code-level analysis is now thorough and has been repeated/re-verified across 4 phases; what remains is exclusively visual and cannot be resolved by more reading.
