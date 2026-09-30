# Phase 16 — Known Limitations

## Product decisions still needed (not implemented, by design)

1. **"Daily Briefing" naming collision** — still unresolved. Two concrete renaming options are proposed in `PHASE16_DAILY_BRIEFING_NAMING_AUDIT.md`, with a recommendation (Option B: keep "Daily Briefing" for the deterministic version, rename the LLM one on `/daily-intelligence` to something like "AI Daily Narrative"). Deciding which surface keeps the name is a product/brand call this audit should not make unilaterally.

## Testing gaps

2. **No live browser/visual/responsive testing was possible this phase.** `mcp__claude-in-chrome__tabs_context_mcp` reported the browser extension is not connected. `PHASE16_RESPONSIVE_VISUAL_TEST_REPORT.md` contains code-level findings only for the 5 required pages (Sidebar, Command Center, Stock Intelligence table, Alert Center, Recommendation Feed) — all clearly labeled as static inspection, not visual confirmation. The Sidebar's absence of responsive/mobile-adaptive classes (first flagged in Phase 15) remains unconfirmed as an actual usability problem — a real desktop/tablet/mobile pass in a connected browser is needed before any responsive code change can be justified as fixing something "objectively broken."
3. **Live backend verification covered 3 representative role/route pairs**, chosen specifically to prove the Part 1 fix end-to-end and re-confirm 2 role gates — not an exhaustive re-check of all 44 authorized routes, since no route/role file was touched this phase and static test coverage already exists for those.

## Documented, not fixed (legitimate, by design — not a limitation of this phase's work, but worth restating)

4. **5 non-authoritative-but-legitimate Outstanding displays remain** (P&L, Predictions Cash Flow, Tally Outstanding tab, Tally Overview tab, Tally Sync) — each already carried its own in-code data-authority comment before this phase explaining why it is intentionally a different source (Tally's own ledger, or a forward-looking estimate for a different use case). Confirmed still correct and untouched; see `PHASE16_OUTSTANDING_USAGE_MATRIX.md`.
5. **`SUGGESTED_COMMANDS`** (`lib/voice/command-matcher.ts`) is now dead code in production (superseded by the role-aware suggestions in `voice-transcript.tsx`) but was left in place because an existing test from an earlier phase's own spec still asserts its exact value. A future phase may retire both together.

## Out-of-scope observation

6. **`login_dashboard.py`** (the legacy Streamlit dashboard, documented elsewhere as not part of the live stack) has its own independent copy of the same `_load_overview_data`/`_compute_kpis` pattern with the identical underlying bug this phase fixed in `overview.py`. Not touched — out of scope, same reasoning as not touching `web/`.

## What is explicitly NOT a limitation (verified this phase)

- The Total Outstanding fix is verified correct via 3 independent methods: direct Python execution of the fixed function, the full regression test suite (3 new tests + 522 pre-existing, all passing), and a live real-HTTP-API round trip through both Express and FastAPI.
- No role permission was weakened; no new permission system was introduced; every existing role gate re-verified live and via the static test suite behaves identically to before this phase.
- No financial calculation was invented — the fix reuses an existing, already-authoritative function verbatim.
- No customer-matching logic was touched.
- `web/` and Git remain untouched.
