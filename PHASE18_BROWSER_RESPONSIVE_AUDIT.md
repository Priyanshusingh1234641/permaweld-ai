# Phase 18 — Read-Only Architecture Audit (Browser Testing Unavailable)

## Part 1 — Browser availability check

Called `mcp__claude-in-chrome__tabs_context_mcp` at the very start of this phase, before any other action. Result, verbatim: **"Browser extension is not connected."** This is the fourth consecutive phase (15, 16, 17, 18) this exact result has recurred. Per this phase's explicit Part 1 instruction, **no code was modified this phase** — what follows is a read-only architecture audit only, with every finding explicitly marked by how it was established.

## Method

Every finding below comes from directly reading the relevant source file this phase (not carried forward from Phase 17's prose). Nothing here is a visual observation — every line is labeled **STRUCTURAL (code-level)** or **UNVERIFIED (requires a real browser)**.

## Sidebar / Navigation (`components/layout/sidebar.tsx`, `app/(dashboard)/layout.tsx`)

- **STRUCTURAL**: `<aside>` is `flex h-screen shrink-0`, width `w-64` (256px) or `w-[68px]` collapsed, a normal flex sibling of the content column (`flex min-w-0 flex-1 flex-col`). No `fixed`/`absolute`/`z-*` classes on the sidebar itself — it cannot overlap content by CSS construction.
- **STRUCTURAL**: no `sm:`/`md:`/`lg:` breakpoint class, no `matchMedia`/`innerWidth` viewport-detection hook, no hamburger trigger, no off-canvas drawer anywhere in `components/layout/`. Collapse is manual only (a button in the sidebar's own footer), not automatic.
- **UNVERIFIED**: whether 256px (or even 68px collapsed) is a workable width choice at 375-430px viewports, whether the remaining ~119-166px of content column is genuinely usable, and whether the manual collapse button is easy to discover/reach on a touch device. **No amount of code reading answers this — it requires an actual rendered viewport.**

## Floating UI collision risk (new finding this phase, code-level)

- **STRUCTURAL**: `VoiceCommandButton` is `fixed bottom-6 right-6 z-50` (bottom-right corner). `VoiceWelcome`'s greeting banner is `fixed bottom-6 left-6 z-50 max-w-sm` (bottom-left corner, up to 384px wide, no explicit right-edge constraint or viewport-relative width cap). These are deliberately placed on opposite corners, so at desktop widths they cannot collide.
- **UNVERIFIED, but specifically identifiable**: at a 375-430px viewport, `VoiceWelcome`'s banner (unconstrained up to 384px from `left-6`) could extend past the right edge of the viewport, into or past where the voice button sits — a real, plausible, specific overlap/clipping risk, not a generic guess. Whether this actually happens depends on the rendered message text length and the browser's exact box-model resolution at that width; **cannot be confirmed without a real browser.**
- **STRUCTURAL**: `CommandBar`'s and `VoiceAssistant`'s dialogs both use the shared `Dialog` primitive (`fixed inset-0` overlay + `fixed left-1/2 top-1/2 w-full max-w-md -translate-x-1/2 -translate-y-1/2`), which centers relative to the viewport at any width and caps at 448px — structurally sound for narrow viewports, but not visually confirmed.

## Command Center (`app/(dashboard)/command-center/page.tsx`)

- **STRUCTURAL**: metric tiles use responsive grid classes (`grid-cols-1`/breakpoint variants); no fixed-pixel container found. The 2 cross-links added in Phase 15 (Historical Intelligence, Recommendations) are present.
- **UNVERIFIED**: actual density/readability at tablet (768px) and mobile (375-430px) widths — whether the page becomes too dense to scan, whether the Daily Briefing/alert-teaser sections stack in a sensible reading order at narrow widths.

## Stock Intelligence / Outstanding Intelligence tables

- **STRUCTURAL**: `stock-intelligence/page.tsx`'s raw `<table>` is wrapped in `overflow-x-auto`; `components/stock/product-stock-table.tsx` wraps its table in `max-h-[480px] overflow-auto`. `components/outstanding/customer-intelligence-table.tsx` (rendered on `/outstanding`) — read in full this phase: its `<table>` is also wrapped in its own `<div className="overflow-x-auto">`, the identical safety pattern used everywhere else. No gap found here; this table is structurally consistent with the rest of the app.
- **UNVERIFIED**: whether the 5-column table (Rank/Customer/Outstanding/Risk/Overdue) remains comfortably readable at 375-430px even with horizontal scroll available, and whether the sort `<select>` above it stays reachable — requires a real browser.

## Alert Center / Recommendation Feed

- **STRUCTURAL**: unchanged since Phase 17's review — Alert Center's card grid is `grid-cols-1 lg:grid-cols-2` (already responsive by class); Recommendation Feed is a simple vertical list (`space-y-3`), structurally incapable of horizontal overflow.

## Role-aware visual testing (Part 4)

- **STRUCTURAL, VERIFIED BY TEST (not visually)**: `getVisibleNavGroups(role)` (Phase 15) is unit-tested for md/desk1/desk2/desk3/desk4 (`tests/nav-config.test.ts`, `tests/sidebar.test.tsx`) — confirms *which* items render for each role, in the DOM, via `@testing-library/react` (a real render, real DOM assertions, but not a real browser viewport). `ROLE_HOME` and the root-redirect fix (Phase 15) are covered by `tests/role-home.test.ts` and `tests/root-redirect-page.test.tsx`.
- **UNVERIFIED**: whether the role-filtered nav *looks* correct and remains reachable at each of the 4 required viewport widths for md/desk1/desk3/desk4 specifically — this requires logging in as each role in a real browser at each width, which was not possible this phase.

## Conclusion

No new code was written. The findings above are either **STRUCTURAL** (provable from source, safe to state with confidence) or **UNVERIFIED** (explicitly requires a real browser and must not be claimed as tested). No new structural gap was found this phase — the one candidate initially suspected (the Outstanding Intelligence customer table lacking its own overflow wrapper) was checked against the actual file and disproven: it already has the identical `overflow-x-auto` pattern used consistently elsewhere. The most concrete, specific, still-open question is the `VoiceWelcome`/`VoiceCommandButton` bottom-corner collision risk at narrow viewports (both new findings this phase) and the long-standing Sidebar-at-phone-width question — both require a real browser to resolve, and per the No Guesswork Rule (Part 11), neither was "fixed" speculatively.
