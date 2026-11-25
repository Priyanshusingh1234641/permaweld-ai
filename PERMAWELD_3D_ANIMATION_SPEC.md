# Permaweld Animation Spec (Reference-Derived)

**Audit/spec document only — no implementation, no CSS written to the codebase.** This is the exact, reusable specification a future implementation phase would follow, derived from the measured timings in `REFERENCE_VIDEO_DESIGN_ANALYSIS.md` and scoped to reuse `PERMAWELD_3D_UI_GAP_AUDIT.md`'s existing-component inventory. Every value below is either a **measured** reference timing or an explicitly labeled **adapted** value (reference timings tuned for a real, daily-use ERP rather than a 15-second marketing loop).

## 0. Ground rules carried over from the existing codebase (must not be violated by a future implementation)

1. **No 3D.** Per the video analysis, the reference itself uses no `perspective`/`rotateX/Y/Z`/`translateZ`. Nothing in this spec introduces any — every effect below is opacity/translate/scale on the 2D plane, matching both the reference and the app's existing `orb-rotate-slow` etc. (which rotate in-plane, not in 3D space).
2. **No new dependency.** Per gap-audit finding G5, zero animation libraries are installed. Every effect below is achievable with plain CSS `@keyframes` + a small amount of React state/interval logic (for count-up and typewriter text), consistent with the existing `page-in`/`orb-*` pattern already in `app/globals.css`.
3. **Reduced-motion is mandatory for every new effect**, following the exact existing pattern:
   ```css
   @media (prefers-reduced-motion: reduce) {
     .animate-NEW-THING { animation: none; }
   }
   ```
   and `motion-safe:` prefix on any Tailwind-applied animation class, exactly as `ai-orb.tsx` already does throughout.
4. **Tailwind v4 cascade-layer gotcha** (previously found and fixed in this codebase — see `metric-card.tsx`'s own hover-lift fix history): a plain unlayered class in `globals.css` always beats a Tailwind-generated `@layer utilities` class regardless of specificity. Any new utility class added to `globals.css` must either stay fully inside `@layer utilities` or use `!` where it intentionally needs to win — this is a known trap in this exact codebase, not a generic warning.
5. **GPU-friendly properties only** — `transform` and `opacity`, never animating `width`/`height`/`top`/`left`/`box-shadow`'s blur radius directly on every frame (the existing hover-lift already follows this: it animates `translate` + a discrete `box-shadow` swap, not a continuously-interpolated shadow).

## 1. Effect 1 — Numeric count-up (closes gap-audit G3, highest-priority per S1 routes)

**Reference measurement:** all stats on screen count up simultaneously over ~1.8–2.2s (0.7s→2.5s), ease-out feel (fast at first, slowing into the final value — consistent with frame-to-frame deltas shrinking as the shown values approach their target in the sampled frames).

**Adapted spec:**
- **Trigger:** once per card, the instant its real value is available (query resolves) — never on every re-render, and never faked while data is still loading (a count-up must start from a real 0 toward a real fetched number, never animate toward a placeholder).
- **Duration:** **900ms** (adapted down from the reference's ~2s — a 2-second count-up is appropriate for a 15-second hero reveal, not for a page a desk user opens dozens of times a day; 900ms reads as "alive" without feeling slow on repeat visits).
- **Easing:** `cubic-bezier(0.22, 1, 0.36, 1)` (a standard "ease-out-quint" — fast start, gentle settle), matching the reference's visual deceleration.
- **Implementation shape:** a small `useCountUp(target: number, durationMs = 900)` hook using `requestAnimationFrame`, formatting through the exact same `formatCompactInr`/`formatNumber` helpers `lib/utils/format.ts` already exports — never a second number-formatting implementation.
- **Scope:** `components/dashboard/metric-card.tsx` (the single shared component 21 of 53 routes already render through) is the correct, smallest integration point — wiring it there automatically reaches every Tier B route without a 21-file change.
- **Reduced motion:** render the final value immediately, no animation frame loop at all (not just a CSS override — this one is JS-driven, so the hook itself must check `window.matchMedia("(prefers-reduced-motion: reduce)")` and skip straight to the end value).

## 2. Effect 2 — Staggered card entrance (closes G4)

**Reference measurement:** cards sharpen out of a blurred skeleton over roughly 0.5–1.5s, broadly top-to-bottom, though the reference's own stagger is loose (several cards visibly complete close together, not a strict one-at-a-time reveal).

**Adapted spec:**
- **Per-card delay:** **40ms × index** (card 0: 0ms, card 1: 40ms, card 2: 80ms, …), capped at a **maximum total stagger window of 320ms** (i.e., delay = `min(index * 40, 320)`ms) so a 20-card grid doesn't take visibly long to finish arriving.
- **Per-card animation:** reuse the EXISTING `page-in` keyframe verbatim (`opacity: 0 → 1`, `translateY(6px) → 0`, 0.28s ease-out) — do not invent a second entrance keyframe; apply it per-card instead of once per-page.
- **Where:** the grid-rendering component for each Tier B/C page (e.g., `command-deck-grid.tsx`'s card-mapping loop) adds `style={{ animationDelay: `${Math.min(index * 40, 320)}ms` }}` to each card alongside `animate-page-in` — additive, no new keyframe, no new CSS file.
- **Reduced motion:** already covered — `animate-page-in` already has a `prefers-reduced-motion` override in `globals.css`; a staggered `animationDelay` on a `animation: none` rule is a no-op, so no new override is needed here.

## 3. Effect 3 — Voice Assistant dialog entrance (closes G6)

**Reference measurement:** the chat panel slides in from the right over roughly 400–700ms (inferred from the ~0.5–1.0s window between the FAB appearing and the panel being fully settled with suggestion chips visible).

**Adapted spec (two options, both reference-honest; a future phase should pick ONE, not both):**
- **Option A — match the reference exactly (slide from the right):** appropriate if the voice dialog is ever redocked to a side panel instead of a centered modal. `transform: translateX(100%) → translateX(0)`, 450ms, same ease-out-quint as Effect 1.
- **Option B — keep the existing centered-modal layout, add a scale+fade (closer to how most centered dialogs read, while still being a direct reference pattern — the reference's OWN phase-4 CTA overlay is exactly this: blur backdrop + scale/fade-in content):** `transform: scale(0.96) → scale(1)` + `opacity: 0 → 1`, 250ms ease-out. **Recommended**, since Permaweld's dialog is centered, not edge-docked, and this keeps the change to one file (`components/ui/dialog.tsx`'s `DialogContent`) rather than restructuring the voice assistant's layout.
- **Backdrop:** already correct — keep the existing `fade-in-0`/`fade-out-0` on `DialogPrimitive.Overlay` unchanged.
- **Reduced motion:** `prefers-reduced-motion: reduce` → render at final state immediately (standard Radix/tailwindcss-animate behavior when the animation classes are simply omitted under that media query).

## 4. Effect 4 — Input-typing and response-streaming simulation (closes G7)

**Reference measurement:** input typing ≈ 25–30 chars/sec; AI response text visibly growing between two ~0.3s-apart samples, consistent with a similar or slightly slower per-character/word reveal rate once streaming.

**Adapted spec:**
- **User input:** this one is **not recommended to simulate** — the reference fakes typing because it's a scripted demo; Permaweld's real text input already reflects the real user's real keystrokes immediately, which is strictly better UX than an artificial typing delay. **No change recommended here** — flagging this explicitly so a future phase doesn't mistakenly add artificial input lag chasing the reference literally.
- **AI response reveal:** this one IS a legitimate, valuable gap to close, since `business-ai-chat-panel.tsx` currently renders the entire answer in one paint the instant the mutation resolves (no perceived "thinking → answering" feel at all). Spec: once a result arrives, reveal the answer text progressively at **~18–22ms per character** (≈ 45–55 chars/sec — a bit faster than the reference's input-typing rate, since this is reading time, not literal typing, and the answer can be long) using a simple `setInterval`/`requestAnimationFrame` substring reveal — not a word-by-word reveal (the reference's own response clearly grows letter-by-letter mid-word at the sampled frame, e.g. "thi" mid-"this").
- **Reduced motion:** render the full answer instantly, no interval at all.
- **Scope:** `components/dashboard/business-ai-chat-panel.tsx`'s turn-rendering — a single component, reused everywhere AI chat answers are shown.

## 5. Effect 5 — Rich chart-in-bubble (closes part of G7)

**Reference measurement:** the AI's answer bubble embeds a small bar chart card directly inline, not just prose.

**Adapted spec:** this is **not purely an animation gap** — it's a response-shape gap (the backend's `ui_action`/tool-result shape would need to carry chart-worthy series data for the relevant tools, which several already do via `GaugeChart`/`MiniSparkline` components that exist but are not currently rendered inside chat answers). Recommending this is **out of scope for an animation spec** and is called out here only so a future phase doesn't conflate "make the text type in" with "also embed a chart," which are two separable pieces of work with very different risk (the first is pure presentation; the second touches what data a tool result carries).

## 6. Effect 6 — Skeleton-to-content transition (closes G8)

**Reference measurement:** no literal skeleton state is shown in the reference (it opens directly into a blurred, not grey-bar, pre-reveal state) — so this effect is an **adapted inference**, not a direct reference measurement: the reference's blur-to-sharp opening (Phase 1, t=0.2–0.5s) is the closest available analogue for "how should a loading state resolve."

**Adapted spec:**
- Replace the flat grey skeleton bar's resolution with a short **cross-fade** (not a blur filter — `filter: blur()` is not GPU-cheap at the scale of a full card grid, and the reference's blur is a one-time hero effect over a single screen, not a repeatable pattern worth paying that cost for on every data refetch): skeleton `opacity: 1 → 0` simultaneously with real content `opacity: 0 → 1`, 150–200ms, no movement.
- Explicitly **not** recommending a literal `blur-to-sharp` filter transition — flagging this as a deliberate adaptation, not an oversight, given the performance-cost tradeoff for a pattern that would run on every data load across every route.

## 7. What this spec deliberately does NOT include
- Any 3D transform of any kind (per §0.1 and the video analysis's G-level finding that the reference itself has none).
- A new top "Search or ask Sage"-style bar — the reference shows this as an *alternate* entry point to the same chat capability Command Deck's embedded panel already provides; adding a second, redundant entry point is a product/IA decision, not an animation one, and is out of scope here.
- Dark mode (the reference never demonstrates its own "Turn on dark mode" suggestion chip being used).
- Any change to RBAC, data-fetching, or business logic — every effect above is presentation-only, triggered by data that is already being fetched exactly as today.

## 8. Dependency/complexity summary for a future implementation phase

| Effect | New files | Modified files | New dependency | Risk |
|---|---|---|---|---|
| 1. Count-up | 1 (`hooks/use-count-up.ts`) | `metric-card.tsx` | None | Low — pure presentation, reuses existing formatters |
| 2. Stagger | 0 | `command-deck-grid.tsx` + similar grid components | None | Low — one `style` prop per card |
| 3. Dialog entrance | 0 | `components/ui/dialog.tsx` | None | Low — shared by every dialog in the app, so must be visually checked against ALL existing dialog usages, not just the voice assistant |
| 4. Response streaming | 0 | `business-ai-chat-panel.tsx` | None | Medium — must not break copy-to-clipboard/accessibility (screen readers should get the full text immediately via `aria-live`, not wait for the visual reveal) |
| 5. Chart-in-bubble | — | — | — | Out of scope (data-shape change, not animation) |
| 6. Skeleton cross-fade | 0 | `components/shared/state-views.tsx` (wherever the shared skeleton lives) | None | Low |
