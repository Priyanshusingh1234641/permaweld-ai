# Dashboard 3D/Motion Redesign — Handoff after Step 3

Branch: `feat/dashboard-3d-redesign`. Source of truth for look/motion: `reference/tally-ai-dashboard.html` (not the earlier reference video — HTML wins wherever they differ). Screenshots of the current result: `reference/screenshots/step3/`.

## What's done

- **Step 2** — shared motion/CSS foundation (tokens, keyframes, 5 reusable motion components) added to `app/globals.css` and `components/motion/`, scoped to `.ai-workspace` only.
- **Step 3** — `/dashboard` rebuilt on that foundation: bento KPI grid, count-up metrics, animated collection-rate gauge, 3D-tilt tender card, animated revenue bar chart, reference-matched dialogs/skeletons.
- **Correction round** (user-requested audit after Step 3) — scope-creep review via git-forensics (detached worktree + Step 0 backup patch), reverted one out-of-scope edit, confirmed reference-value fidelity, saved verification screenshots, logged a transient unrelated 500.
- **Plus Jakarta Sans** — added self-hosted via `next/font/google`, scoped to `.ai-workspace`, live-verified on 2 table-heavy pages for overflow/alignment.

All work is uncommitted on this branch except the pre-existing `5a3dbb2` baseline. No backend/API/agent_core/fastapi_service/server files touched. `npx tsc --noEmit` and `npx eslint` clean throughout.

## Files changed (this redesign only — excludes unrelated in-flight work already in the tree)

| File | What |
|---|---|
| `app/globals.css` | +312 lines: all new tokens/keyframes/utility classes (see below), plus the Plus Jakarta Sans font-family override |
| `app/layout.tsx` | Added `Plus_Jakarta_Sans` via `next/font/google`, `--font-jakarta` variable on `<html>` |
| `app/(dashboard)/dashboard/page.tsx` | Full redesign (+582/-169): bento grid, motion components wired in |
| `components/motion/stagger.tsx` *(new)* | `Reveal`, `Stagger` |
| `components/motion/count-up.tsx` *(new)* | `CountUp` |
| `components/motion/tilt-3d.tsx` *(new)* | `Tilt3D` |
| `components/motion/animated-gauge.tsx` *(new)* | `AnimatedGauge` |
| `components/motion/draw-path.tsx` *(new)* | `DrawPath` |
| `components/dashboard/tender-stack-card.tsx` *(new)* | Real-data 3D tender card (uses `Tilt3D`) |
| `components/dashboard/metric-card.tsx` | `CountUp` integration, `highlight` prop, hover-lift consolidated onto `Card`'s own default |
| `components/ui/card.tsx` | `hoverLift` prop (`"lift" \| "shadow" \| "none"`, default `"lift"`) |
| `components/ui/dialog.tsx` | Replaced dead `tailwindcss-animate` class references (plugin isn't installed — they were silently inert) with real `data-state`-driven keyframes |
| `components/ui/skeleton.tsx` | `variant` prop (`"pulse"` default, `"shimmer"` opt-in) |
| `components/shared/state-views.tsx` | `SectionSkeleton`/`CardSkeleton` pass through the new `variant` prop |
| `components/charts/revenue-trend-chart.tsx` | Custom `shape` renderer (`AnimatedBar`) replacing recharts' built-in (non-transform) bar animation; tooltip now shows exact en-IN ₹ (`formatInr`) while the axis stays lakh/crore-compact |
| `app/(dashboard)/sales-intelligence/page.tsx` | One `Card` (customer/product driver tables) set to `hoverLift="shadow"` |
| `app/(dashboard)/stock-intelligence/page.tsx` | One `Card` (stock-change history table) set to `hoverLift="shadow"` |
| `app/(dashboard)/command-deck/page.tsx` | `useSearchParams().get("ask")` wired to `BusinessAiChatPanel`'s new `initialQuestion` prop |
| `components/dashboard/business-ai-chat-panel.tsx` | Added `initialQuestion` prop + auto-submit effect (~23 lines; file also carries pre-existing unrelated diff from other in-flight work — not part of this redesign) |
| `tests/command-deck-page.test.tsx` | Added `useSearchParams` to the file's `next/navigation` mock (regression fix caused by the command-deck change above) |

`components/stock/sales-import-panel.tsx` was touched then **reverted** — it belongs to a separate, untouched in-flight feature; confirmed byte-identical to the Step 0 backup.

## Tokens added (`app/globals.css`, inside `.ai-workspace`)

```
--radius-card: 22px
--ease-spring: cubic-bezier(0.2, 0.8, 0.2, 1)
--shadow-card-rest:  0 1px 0 rgba(255,255,255,.9) inset, 0 14px 30px -14px rgba(63,90,68,.18), 0 2px 6px rgba(0,0,0,.03)
--shadow-card-hover: 0 30px 50px -18px rgba(63,90,68,.32), 0 4px 10px rgba(0,0,0,.05)
--dur-card-rise: 700ms      --dur-card-hover: 350ms      --stagger-step: 70ms
--dur-count-up: 1400ms      --delay-count-up: 250ms
--dur-draw: 1600ms          --delay-draw: 400ms
--dur-chat-in: 600ms        --dur-dialog: 200ms
--dashboard-canvas: #ebeae5
--font-sans / --font-display: var(--font-jakarta), ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif
```

All exact values taken from `reference/tally-ai-dashboard.html`'s own stylesheet, not estimated.

Classes: `.dashboard-canvas`, `.card-hover-lift` / `.card-hover-shadow`, `.animate-card-rise` (`@keyframes card-rise`), `.animate-bar-grow` (`@keyframes bar-grow`), `@keyframes path-draw`, `.tilt-scene` / `.tilt-stack` / `.tilt-layer` / `.tilt-shine` (+ `@keyframes tilt-float`), `.dialog-overlay` / `.dialog-content` (+ in/out keyframes), `.skeleton-shimmer` (+ `@keyframes skeleton-shimmer-sweep`). All gated by one shared `@media (prefers-reduced-motion: reduce)` block that disables every animation above.

## Motion components and props

- **`Reveal({ index?, children, className })`** / **`Stagger({ children, className })`** (`components/motion/stagger.tsx`) — card rise-in (translateY 22→0, scale .98→1, 700ms, `--ease-spring`), `index * 70ms` stagger. `Stagger` auto-indexes a flat list of children; for a grid, call `<Reveal index={i}>` directly per item instead (wrapping breaks `col-span-*`/`row-span-*` on the child). Renders final state immediately under `prefers-reduced-motion`.
- **`CountUp({ value, format?, className })`** (`components/motion/count-up.tsx`) — animates a number via `motion/react`'s `animate()`, exact ease `1-(1-p)^3`, 1.4s/250ms delay. `format` defaults to `formatNumber`; pass `formatCompactInr` for lakh/crore currency tiles. Renders `DataNotAvailable` for null/undefined — never animates toward a fabricated value.
- **`Tilt3D({ children, className })`** (`components/motion/tilt-3d.tsx`) — pointer-tracked perspective tilt, sets `--rx`/`--rz`/`--sx`/`--spread` custom properties for children to consume (see `tender-stack-card.tsx`). Off on touch (`(hover:hover) and (pointer:fine)`) and under reduced motion.
- **`AnimatedGauge({ value, label?, trackColor?, fillColor?, className })`** (`components/motion/animated-gauge.tsx`) — semicircular arc gauge, `value` is 0–100 (caller clamps/validates upstream). Reproduces the reference's two-rAF reset-then-transition pattern (one targeted, commented `eslint-disable` for `react-hooks/set-state-in-effect`, matching this codebase's existing precedent).
- **`DrawPath`** (`components/motion/draw-path.tsx`) — SVG `<path>` wrapper, `pathLength={1}` stroke-dash reveal, `var(--dur-draw)`/`var(--delay-draw)`.

All five respect `useReducedMotion()` and animate only `transform`/`opacity` (the chart bar and gauge use `stroke-dashoffset`/`transform`, no layout-affecting properties).

## Decisions made

- **Plus Jakarta Sans scoping** — self-hosted via `next/font/google` (weights 400/500/600/700/800), variable defined globally on `<html>` but only takes visual effect where `.ai-workspace`'s own `--font-sans`/`--font-display` point at it; `font-family` had to be explicitly redeclared on `.ai-workspace` itself (not just the custom property) because CSS inheritance locks a descendant's computed value at `body`'s pre-override font. Nothing outside `.ai-workspace` changed.
- **Shadow tint** — `--shadow-card-rest`/`--shadow-card-hover` use `rgba(63, 90, 68, …)`, i.e. the sage `--data-accent` color, not a neutral gray — matches the reference's own tinted-shadow look.
- **Tender card: real fields only, relabel honestly** — the real tender model has no `deadline`/`due date` field anywhere; `TenderStackCard` shows only real fields (client, service type, value, status) on the front layer and never fabricates a date. User explicitly chose this over dropping the widget or inventing a field.
- **`hoverLift` variants** — `Card`'s default is `"lift"` (translateY(-6px) + shadow swap, matches the reference everywhere) since every real route is inside `.ai-workspace`. `"shadow"` (shadow-only, no translate) is used on large table/chart/form cards where a 6px jump would visually disturb table rows — applied to sales-intelligence's driver tables and stock-intelligence's history table. `"none"` opts out entirely.
- **Dialog animation fix** — pre-existing `data-[state=open]:animate-in …` classes referenced a Tailwind plugin (`tailwindcss-animate`) that isn't installed; they were silently inert (overlay never actually faded). Replaced with real keyframes keyed off Radix's own `data-state` attribute.

## Known issues (not fixed, out of scope)

- The shared sidebar has no responsive collapse logic anywhere in its component tree (pre-existing, confirmed via exhaustive grep) — the new responsive KPI grid itself works correctly at mobile widths (verified via computed `grid-template-columns`), but the sidebar doesn't collapse alongside it.
- A transient "Request failed with status 500" was observed once on the AI chat during live testing of the `initialQuestion` auto-submit wiring. A second, different question through the identical code path succeeded immediately after. Could not correlate to a server log line (express/fastapi task logs only contain entries from the first ~2% of each file, all from an unrelated earlier session) — logged here, not fixed.

## Pending — Step 4 (not started, needs explicit go-ahead)

- AI surfaces: orb blinking-eyes/floating-idle/thinking-pulse states, `VoiceAssistant` chat-panel reference styling, and the centered-modal-vs-side-panel layout decision (needs a before/after comparison presented to the user before picking one).
- Deferred from the Step 1 clarifying question: apply the same KPI/motion treatment to the 4 desk home pages (`/sales`, `/tender`, `/outstanding`, `/stock`).
