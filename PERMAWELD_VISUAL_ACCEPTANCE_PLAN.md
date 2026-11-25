# Permaweld Visual Acceptance Plan

**Audit/planning document only — no implementation.** Defines how a future implementation of `PERMAWELD_3D_ANIMATION_SPEC.md` would be verified against `REFERENCE_VIDEO_DESIGN_ANALYSIS.md`, route by route, before any batch is considered complete. This plan does not claim any route currently passes it — it is the acceptance process for work that has not yet been done.

## 1. Principles (carried over from this audit's own findings, so acceptance can't drift from what was actually measured)

1. **Never accept on colour/card-styling alone.** Per the gap audit's own instruction, a route only passes if the specific animation effect(s) it was supposed to receive are observed actually running, not merely that `.ai-workspace` is applied.
2. **Score against the Tier/Severity map already produced**, not a fresh ad-hoc judgment per route. `PERMAWELD_3D_UI_GAP_AUDIT.md` §1/§4 is the source of truth for which routes are expected to gain which effect.
3. **No claim of visual completion without real browser evidence** (live screenshot or short screen recording), per the same standard the prior UI-rollout phase already established and that this audit's own instructions repeat.
4. **Reduced-motion and performance are pass/fail gates, not optional notes** — a route that looks right but breaks `prefers-reduced-motion` or regresses load performance does not pass.

## 2. Per-route verification checklist (run once per route, every route that received a change)

For each route touched by a future implementation phase:

- [ ] **Static check (pre-condition, not the test itself):** `.ai-workspace` scope still present, palette unchanged (regression guard — this audit found it already correct everywhere; verify it hasn't been accidentally removed).
- [ ] **Effect-specific functional check**, selected from the Tier/Severity map:
  - Tier A/B routes with Effect 1 (count-up): open the route with network throttled enough to observe the transition (or capture 3–5 screenshots at 150ms intervals across the load), confirm the displayed number genuinely animates from a lower value toward the real fetched value, not an instant jump.
  - Any route with Effect 2 (stagger): capture a short frame sequence on first load, confirm cards appear in increasing-delay order, not simultaneously.
  - Voice Assistant dialog (global, checked once, not per-route): open/close the dialog from at least 3 different routes, confirm the chosen entrance (slide or scale+fade per spec §3) plays identically every time, never a bare pop.
  - Command Deck / anywhere AI chat answers render (Effect 4): ask a real question, confirm the answer visibly builds in rather than appearing all at once; confirm the full answer is still immediately present in the DOM for screen readers (inspect via `read_page`/accessibility tree, not just visually) — the visual reveal must not delay the accessible text.
- [ ] **Regression check:** every pre-existing behavior on the route still works — RBAC gate unchanged, data still real (no fabricated/placeholder values introduced to make an animation "look better"), existing hover-lift (Tier B routes) still present and unbroken.
- [ ] **Reduced-motion check:** with `prefers-reduced-motion: reduce` emulated (browser dev tools or OS setting), repeat the functional check — the effect must be fully absent (final state shown immediately), never half-applied or stuck mid-animation.
- [ ] **Desktop + mobile viewport check:** repeat the functional check at a standard desktop width and a standard mobile width (the app is responsive; an effect that only works at one breakpoint is incomplete).
- [ ] **Evidence captured:** a screenshot sequence or short recording saved alongside the route's entry in the completion report for that phase — never a route marked "done" without an attached artifact.

## 3. Cross-cutting checks (run once per implementation batch, not per route)

- [ ] **`npx tsc --noEmit` clean** across the whole `next-app` tree.
- [ ] **`npm run lint` clean** on every changed file.
- [ ] **Relevant `npm test` suites pass** — any new hook (e.g. `use-count-up`) gets its own unit test (does it count up over the right duration, does it skip straight to the final value under reduced motion, does it never animate toward a stale/placeholder value); any changed shared component (`dialog.tsx`, `metric-card.tsx`, `business-ai-chat-panel.tsx`) gets its existing test suite re-run, not just the new behavior.
- [ ] **No new dependency introduced**, per the animation spec's own §0.2 — `package.json`/`package-lock.json` diff reviewed to confirm this explicitly on every batch.
- [ ] **Performance spot-check, honestly scoped:** this plan does **not** call for fabricated FPS numbers (matching this whole audit's own "never invent a measurement" rule). Instead: open DevTools' Performance panel, record 2–3 seconds across a route's load/animation, and confirm (a) no long task over ~50ms attributable to the new animation code, and (b) the animated properties are `transform`/`opacity` only (checked via the "Rendering" tab's paint-flashing overlay — a card that triggers a full repaint on every animation frame is a real regression, not a style nitpick).
- [ ] **No production restart, no deploy** — verification runs against the existing dev server only, per this project's standing constraint.

## 4. Batch structure (mirrors the gap audit's own severity tiers, highest-value first)

| Batch | Routes | Why this order |
|---|---|---|
| 1 | `/dashboard` only | The single closest functional analogue to the reference's own hero screen (§3 of the gap audit) — the right place to validate the whole Effect 1 (count-up) implementation once, in isolation, before it fans out |
| 2 | The remaining 8 S1 routes (`/pnl`, `/cash-flow`, `/gst`, `/outstanding`, `/salary`, `/working-capital`, `/stock`, `/stock-movement`) | All consume `metric-card.tsx` directly — once Effect 1 is correct on `/dashboard`, these 8 inherit it for free; this batch exists to verify that inheritance actually holds for each route's real data shape (e.g. percentage values vs currency vs plain counts may need different count-up formatting, not assumed identical) |
| 3 | Command Deck (`/command-deck`) specifically | The one route combining Effects 1, 2, and 4 together — verified last among the "rich" routes because it is the highest-complexity combination and should not block the simpler, higher-volume S1 batch above it |
| 4 | Global Voice Assistant dialog (Effect 3) | Cross-cutting, checked once but across several routes per §2's instruction, independent of the other batches |
| 5 | S2 routes (10 routes) | Lower individual value; batched together once the shared-component work from batches 1–3 is already proven |
| 6 | S3 routes (34 routes) | Lowest priority — for most of these, the only applicable change is the baseline hover-feedback gap (G9), not any reference-specific effect; batch last, and only if the product owner decides universal hover-feedback is worth doing for its own sake rather than as reference-matching |

## 5. Sign-off criteria for the whole effort (not just one batch)

A future implementation is only called "reference-matched" when:
1. Every route in Batches 1–4 above has a checked, evidenced §2 checklist.
2. The cross-cutting §3 checks pass on the final combined diff, not just per-batch.
3. A fresh side-by-side comparison — the reference video's Phase 1–3 frames (already extracted and catalogued in `REFERENCE_VIDEO_DESIGN_ANALYSIS.md`) next to equivalent live Permaweld screenshots — is produced and attached to the final completion report, so the comparison is visual and reviewable, not just a checklist of green checkmarks.
4. No route claims completion based on "same colours and card styling" alone — every claim traces to a specific checked box in §2.

## 6. What this plan explicitly does not cover
- Batches 5–6 (S2/S3 routes) are included for completeness but are **not required** for the effort to be considered successful — per the gap audit's own finding that most of those routes have no direct reference analogue at all (adding count-up to a page with no numeric stat grid, for instance, is not a reference-matching activity, it would be invention).
- This plan does not itself authorize any implementation — per the task's explicit restriction, it is a plan for work that has not started and requires separate approval before any batch begins.
