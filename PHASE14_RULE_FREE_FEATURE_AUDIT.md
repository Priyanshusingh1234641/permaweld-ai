# Phase 14 — Rule-Free Smart Features Audit

Re-reviewed `PHASE11_SMART_FEATURE_ROADMAP.md`, `PHASE11_RECOMMENDED_NEXT_PHASE.md`, and `PHASE12_KNOWN_LIMITATIONS.md` against what Phase 12 actually shipped, to find anything genuinely safe, rule-free, and still undone.

## What Phase 11's Priority A list already covered (confirmed unchanged)

A7, A8, B6, B7, E3, E5, I3 — already live before Phase 12, unchanged. A6 (reorder wiring), A4 (dispatch trends), C4 (product sales trends), E1 (top-5 risks), F1 (MD briefing, as a manual send), G1 (recommendation feed) — all built in Phase 12. This leaves 5 items to re-evaluate: B1, B8, E2, F2/F3/F6, I1, I2.

## Re-evaluated candidates

### B1 (daily collection progress) / E2 (biggest changes since yesterday)
**NOT SAFE to build now** — not because of a missing rule, but because of insufficient real elapsed time. Both need multiple days of accumulated real daily-snapshot history; confirmed only one day (2026-09-05 to 2026-09-06) has passed since Phase 12, and this is a local development environment, not a continuously-running deployed server — the 7am snapshot job has not had the operational opportunity to accumulate the history these features need. No code change would help; this remains an operational, not a technical, blocker.

### B8 (MD daily collection briefing)
**NOT SAFE to build as a separate feature** — investigated whether this needs its own dedicated view distinct from what already exists. Found: Phase 12's MD Daily Briefing (`build_daily_briefing()`, sent via the Phase 12 manual-trigger button) already includes an Outstanding section covering collection priority (B6) and aging (B7) content. Building a second, separate "collection briefing" surface would duplicate this — rejected specifically to avoid creating parallel/competing summaries of the same real data.

### F2/F3/F6 (critical outstanding/stock/data-quality alerts, as automatic scheduled sends)
**NOT SAFE to build this phase.** These are technically rule-free in the narrow sense — the underlying CRITICAL/HIGH severity classifications already exist as real, deterministic rules (OutstandingAgent's aging+amount classification, Stock's real out-of-stock detection, existing data-quality checks) and no new threshold would be invented. However, building them would mean adding 3 new automatic external-send cron jobs, which:
- Directly expands the automation surface this project has been deliberately cautious about (Phase 12 Part 8 chose manual-trigger-only for the MD Daily Briefing for exactly this reason — the Approval Engine still has zero real production callers, confirmed unchanged).
- Has no decided delivery parameters (recipient list, check frequency, and — critically — anti-repeat logic to avoid re-sending the same still-critical alert every time the job runs) — the same class of gap that made Phase 12 defer F1 to a manual design instead of guessing.
- Is explicitly the kind of "sounds useful" feature this phase's own instructions caution against building without being asked, and is a scheduler-safety-adjacent change in a phase whose Part 3 was about *auditing*, not *expanding*, scheduled automation.

**Recommendation, not implemented**: if desired, the safer analogue of F1's manual pattern — an md-only "check critical alerts now" manual trigger reusing the existing alert-severity data, not a new cron job — would fit this project's established caution better than an automatic scheduled send. Left for explicit future approval.

### I1 (specific stock voice queries by product name)
**NOT SAFE within the current voice architecture without a real change to it.** The existing voice command matcher (`command-matcher.ts`) is a fixed-trigger-phrase system — every intent's triggers are a small, hand-written, exact list. `GET /stock/products/:name` genuinely exists and is genuinely usable, but querying it by voice requires extracting an arbitrary, spoken product name as a parameter, which the current architecture cannot do. Two options were considered and both rejected for this phase:
- Pre-generating one fixed trigger phrase per real product name (~140 products) — would go stale as products are added/removed without a redeploy, and risks real trigger collisions between similarly-named products (e.g. "Omega 22" vs. a hypothetical "Omega 220"), which is exactly the kind of fragile, silently-wrong behavior this project's testing conventions exist to prevent.
- Extending the matcher itself to support free-form parameter extraction — a genuine architecture change, well beyond "minimal changes," and out of scope for a phase focused on auditing before building.

**Recommendation, not implemented**: a future, explicitly-scoped phase that deliberately extends the voice command matcher's capabilities (not just its intent list) would be the right context for this, not a "while we're at it" addition here.

### I2 (follow-up/context-aware voice commands, general)
**Already substantially addressed.** Phase 12 built the Voice Follow-Up Rule's one concrete instance (`why_priority`, following `follow_up_priority`). A more general context-tracking system (arbitrary follow-ups after any query, not just this one pair) would be a real architecture extension, similar in kind to I1's blocker — not attempted here for the same reason.

## Conclusion

**No new rule-free smart feature was found safe to build this phase.** Every remaining Priority A candidate from Phase 11 is either already live, blocked on real elapsed operational time (not a rule or code gap), would require expanding automated external-send surface in a way inconsistent with this project's established caution, or would require a genuine voice-architecture extension beyond this phase's "minimal changes" scope. This is the honest result of the audit, not a shortfall — Phase 14's other tracks (Express architecture, integration testing, scheduler safety, technical-debt cleanup) delivered the phase's real value instead.

Zero features were implemented under this track. Zero business rules were invented to manufacture a feature to build.
