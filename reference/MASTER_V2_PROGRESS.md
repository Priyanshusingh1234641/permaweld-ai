# MASTER TASK v2 — Progress

Source of truth: `reference/tally-ai-dashboard.html` + `reference/permaweld-dashboard-preview.png` (dashboard/JARVIS panel layout target — names/amounts in it are examples only, never copied as real data). Branch `feat/dashboard-3d-redesign`. Never push. Dev server on port 3001; port 3000 is a stale build — ignore.

If resuming after a compaction/restart: re-read this file, continue from "Next step" at the bottom of the last completed part.

## Part A — Global look (all pages)

**Status: in progress, not yet committed.**

### A.1 — One warm canvas, no card-in-a-card
- `--dashboard-canvas: #ebeae5` hoisted from `.ai-workspace`-only to `:root` (`app/globals.css`), and `.ai-workspace`'s own `--background` now points at it too.
- `app/(dashboard)/layout.tsx`'s `<main>` now paints `bg-[var(--dashboard-canvas)]` directly, so the canvas fills the whole content area edge-to-edge on every route regardless of a given page's own content height — not a per-page opt-in class.
- Stripped the `rounded-[var(--radius-card)] bg-background p-4 lg:p-6` "second card" wrapper from all 48 pages that had it (every route except the 5 already-redesigned ones: dashboard/sales/tender/outstanding/stock), leaving `ai-workspace` (+ existing `space-y-*`) only.
- **Card-section audit for form/table pages** (user's explicit requirement — never raw form fields/tables floating on the grey canvas): added a real `<Card><CardContent>` wrapper around 10 pages confirmed to have zero Card usage of their own: `/admin/users`, `/admin/settings`, `/data-entry`, `/invoices`, `/quotations`, `/tally`, `/visits`, `/predictions`, `/import-planning`, `/pattern-intelligence`. `/gmail` was checked and found already self-carded (manual `border bg-surface rounded` panels) — left as-is.
  - **Not yet exhaustively audited**: ~27 other pages/components still use the small `uppercase tracking-wide` eyebrow-label pattern or haven't been individually checked for raw-on-canvas content (e.g. `learning-intelligence`, `daily-report`, `sales-intelligence` tables, `tally-connect`). These were lower-confidence risk (partial existing Card usage in their tab components) and deferred — Part E's screenshot pass should catch any real misses.
- **To verify in Part E**: screenshot 5 of the Card-wrapped pages (`/quotations`, `/data-entry`, `/admin/users`, `/invoices`, `/tally`) to confirm per the user's explicit instruction.

### A.2 — Sidebar: icon rail by default, persisted
- `stores/ui-store.ts`: `sidebarCollapsed` now defaults `true`, wrapped in zustand's `persist` middleware (`partialize` to only that one field — everything else in the store stays session-only, never persisted).
- `components/layout/sidebar.tsx`: Collapse toggle and Sign-out buttons rewritten to a single constant DOM structure (never swapped for a differently-shaped one), wrapped in a real `Tooltip` like every nav item already was, label kept in the DOM via `sr-only` (not conditionally removed) so it's always reachable by text query / assistive tech even while collapsed.
- Nav-item active tint, mobile drawer: unchanged.

### A.3 — Remove the top white strip; avatar menu joins the header row
- `components/layout/topbar.tsx` rewritten: no longer a separate bordered/white `<header>` strip — blends into the canvas. Renders ONE row per page: title/greeting (left) + AI-ask input + notification bell + theme toggle + avatar dropdown (right) — always, not gated behind the old `minimal` flag (search/bell used to be hidden on "minimal" pages).
- New `pageHeaderGreeting` flag (`stores/ui-store.ts`, replaces `pageHeaderMinimal`) tells TopBar to show a real "{greeting}, {firstName}" + role line (computed from the authenticated user) instead of a plain title/subtitle — used by `/dashboard` + the 4 desk pages (`/sales`, `/tender`, `/outstanding`, `/stock`), which no longer render their own duplicate `DeskPageHeader`/inline header block (removed; `DeskPageHeader` component itself retired from `components/dashboard/desk-page-header.tsx`, its `greeting`/`firstNameTitleCase`/`ROLE_LABEL` helpers kept and now imported by TopBar).
- Avatar dropdown keeps every action the old one had (name + role label, Sign out) — role now shown via `ROLE_LABEL` (e.g. "Managing Director") instead of the raw role code, in both the TopBar dropdown and the sidebar's own profile block/tooltip.
- **To verify in Part E**: login → logout for `md` and one desk role, confirm every link reachable.

### A.4 — No ALL CAPS
- `MetricCard` (every KPI tile app-wide) label no longer uppercase.
- `VoiceHelp`'s "What can I say?" heading, the sidebar's nav group labels (e.g. "Overview") and wordmark subtitle, and the sidebar/TopBar role display — all de-capsed. Role codes (`md`, `desk1`, …) now shown via `ROLE_LABEL` everywhere, never raw.
- **Not done**: a further ~90 small `uppercase tracking-wide` field-label/table-header eyebrows scattered across ~35 unrelated pages/components (e.g. `learning-intelligence`, `daily-report`, approval detail view). Scoped decision: these read as a distinct, common "micro-label" convention (field labels, table column headers) rather than the "section titles/names" the instruction's own examples (OVERVIEW, WHAT CAN I SAY?, a person's name) pointed at, and sweeping all ~90 would touch dozens of pages outside this redesign's scope. Flagging for your call — say the word and I'll do the full sweep.

### A.5 — No internal/developer text
- Fixed the exact two examples named: `OutstandingAgent` (3 occurrences — `/outstanding` page captions) and the literal "Composed from OutstandingAgent, InventoryAgent, SalesIntelligenceAgent…" string (`daily-business-intelligence.tsx`), rewritten to plain business language.
- **Not exhaustively audited**: a full-app grep for internal names/tool names/phase numbers in rendered text returned ~57 files, but the overwhelming majority were code-comment matches, not real UI leaks — a reliable automated filter wasn't feasible in the time available. Flagging as a follow-up; Part E's screenshot/verification pass is the next real chance to catch any more.

### A.6 — Colour
- Not yet separately audited beyond what A.1/A.4 touched. `--nav-active`/`--data-accent` (sage) vs `.ai-workspace`'s `--accent` (indigo) were already the intended two-accent split before this task; no change made here yet.

### A.7 — Floating orb/mic padding
- `<main>` already carries `pb-24` (added in the earlier visual-review pass specifically for this). Not independently re-verified against the new canvas-on-`<main>` change yet — check in Part E's screenshots.

### Verification run
- `tsc --noEmit`: clean.
- `eslint` on every touched file: clean.
- `vitest run tests/`: fixed a real regression in `tests/sidebar.test.tsx` caused by the new collapsed-by-default + Tooltip-everywhere behavior (added a `TooltipProvider` test helper, reset `sidebarCollapsed` per describe block, rewrote the "desktop" test to reflect the new default). Full-suite parallel runs show a different, unrelated ~15-20 file subset failing each run (none of which this session touched — `ai-outcome-capture`, `daily-report-page`, `login-page`, `command-deck-page`, etc.) while every one of those passes cleanly when run in isolation or small groups — this looks like pre-existing cross-worker test flakiness under full parallel load, not a regression from this part. A single-worker (`--no-file-parallelism`) run is in progress to confirm before commit. One confirmed pre-existing, unrelated failure: `voice-transcript-suggestions.test.tsx` (ambiguous `/sales/i` regex match) — caused by an already-uncommitted change to `lib/voice/command-intents.ts` from before this session (not touched this session, per the "never touch unrelated uncommitted work" rule).

**Next step**: get the single-worker vitest confirmation, commit Part A (`git add -p` where files carry unrelated pre-existing uncommitted changes), then start Part B (`/dashboard` restructure).
