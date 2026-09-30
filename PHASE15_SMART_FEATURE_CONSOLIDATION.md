# Phase 15, Part 5 — Smart Feature Consolidation Audit

Classification key: **A** current separation correct, leave alone. **B** navigation grouping can improve. **C** existing pages should cross-link. **D** dashboards should contain a safe entry point. Safe changes were restricted to: destination already exists, requesting role already has permission, no new backend logic, no data-authority change.

## A — Correct as-is (no change)

- **Daily Intelligence vs Dashboard vs Command Center vs Historical Intelligence vs Outstanding/Stock/Quotation Intelligence** as separate pages — each computes or displays something distinct (different time grain, different data authority, or a genuinely different generation mechanism — see the Daily Briefing finding below). Confirmed via source inspection, not assumption.
- **Quotation Intelligence** — already consolidated as a tab inside `/quotations` rather than a separate route. No change needed; this is the pattern the other fragmented-seeming features are being compared against.
- **Alert Center / Alert History** — correctly separate (current state vs. historical log), correctly adjacent in nav, correctly both `roles: []`.

## C — Cross-links added (implemented this phase)

1. **Command Center → Historical Intelligence.** Command Center's "What Changed Since Last Snapshot" section computes yesterday-vs-today deltas for the same metrics Historical Intelligence trends over longer windows, but had no path from one to the other. Added `<Link href="/historical-intelligence">View full history in Historical Intelligence</Link>` directly under the metric-tile grid. Destination already exists, same md-only permission, zero new logic.
2. **Command Center → Recommendations.** The "Daily Briefing → Important Actions" section is a curated subset of the same recommendation feed `/recommendations` shows in full, with no link out. Added `<Link href="/recommendations">View the full Recommendation Feed</Link>` after that section. Same safety profile as above.

Both links reuse the exact `<Link>` + `<ArrowRight>` pattern already used elsewhere on the same page (the existing `/alert-center`/`/alert-history` teasers) — no new UI pattern introduced. Verified via the pre-existing `command-center-page.test.tsx` (18 tests, all still passing after the additions) plus a full `tsc`/`eslint`/build pass.

## Naming collision (Part 4 evidence, precisely traced) — NEEDS PRODUCT DECISION, not implemented

Traced to source rather than assumed:

- Main Dashboard's "Good Morning — Daily Briefing" and Command Center's "Daily Briefing" section call the **identical** endpoint (`/api/agent-core-test/daily-summary`, Phase 1's deterministic template composition — explicitly commented in code as "NOT an LLM call"). Same data, two pages.
- `/daily-intelligence`'s "Daily Briefing" tab calls a **different** endpoint (`/api/command-center/daily-briefing`, the LLM-generated briefing from `agents/orchestrator.py`).

All three surfaces use the literal label "Daily Briefing" with zero visual cue that one of them can compose free-form language (LLM) while the other two can only recombine numbers already visible elsewhere on the same screen (deterministic template). A user reading "Daily Briefing" on `/daily-intelligence` has no way to know its trust model differs from the one on Dashboard/Command Center.

**Why this was not fixed as a "just a label" safe-now change:** picking which of the three should keep the name "Daily Briefing" and what the other(s) should be called instead is a product decision about how this project wants to present the LLM-generated vs. deterministic distinction to users — not something this audit should decide unilaterally, even though the code change itself would be a one-line JSX string edit. Renaming the wrong one, or renaming without a clear replacement, risks making the collision worse rather than better.

**Proposed options, for the user/MD to choose from** (any of these is a trivial, safe, text-only follow-up once decided):
- Keep "Daily Briefing" for the LLM-generated one (`/daily-intelligence`, since that page's whole identity is narrative synthesis); rename the deterministic Dashboard/Command Center sections to **"Business Summary"** or **"Today at a Glance"**.
- Or the reverse: keep "Daily Briefing" for the deterministic, always-traceable-to-a-number version (arguably the safer one to call a "briefing" given this project's anti-hallucination stance), and rename the LLM one on `/daily-intelligence` to **"AI Daily Narrative"** or **"AI Summary"** to make its different trust model explicit in the label itself.

No code was changed for this finding. Recommended as a named Phase 16 candidate in `PHASE15_IMPLEMENTATION_REPORT.md`.

## D — Dashboard entry points

Both Main Dashboard and Command Center already contain real, working entry points into their related Smart Features (Outstanding, Stock, Quotation, Sales tiles link out already, pre-dating this phase). No missing entry point was found beyond the two cross-links added above.

## B — Navigation grouping

No grouping change was made. The 9 nav groups are topically sound; the two items whose role is narrower than their group's typical role (Customer Lookup, Import Planning — both filed by topic, gated by their own real page role) were reviewed and are already correctly labeled with their true `roles` value post-Part-10-fix, so a role-mismatched user simply doesn't see them rather than seeing a misleading grouping.
