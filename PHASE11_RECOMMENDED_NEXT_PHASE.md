# Phase 11 — Recommended Phase 12 Scope

Based on `PHASE11_SMART_FEATURE_ROADMAP.md`'s Priority A list and the two live risks surfaced during this audit. This is a recommendation only — Phase 12 has not started and will not start without explicit approval.

## Recommended Phase 12 scope (in order)

### 0. Pre-work: review the existing `/api/client/:name` identity-matching risk
Not a new feature — a review of something already shipped. This audit found concrete evidence (real colliding name variants) that the existing md-only Customer 360 endpoint silently merges distinct customers/sites via substring matching. Recommend this be looked at before or alongside Phase 12, independent of whatever else is scoped, since it's a live behavior today, not a future one. This is a decision item (see Gap 8), not necessarily a code fix — the cheapest safe interim step is likely tightening the match to exact/case-normalized only, which trades overmerging risk for undercounting risk (the safer direction).

### 1. Wire up already-built stock intelligence
Expose `A6` (purchase/reorder candidate suggestions) in the live `/stock-intelligence` mode list and page. Code and tests already exist (`InventoryAgent._reorder_recommendations()`) — this is integration work, not new logic. Smallest-effort, real value.

### 2. Ship the standalone recommendation feed (G1)
Expose the existing real, deterministic `build_daily_briefing()` composition as its own page/API rather than leaving it buried inside Command Center. No new business logic — direct reuse of already-computed, already-labeled real data.

### 3. Build two straightforward real-data extensions
`A4` (dispatch-based stock consumption trends) and `C4` (product sales trends) — both pure arithmetic on already-loaded real data, no missing business rule, no new data collection.

### 4. Extend Top 5 risks (E1)
Trivial — change an existing slice from 3 to 5 items.

### 5. One small MD conversation to unlock a batch of Priority B features cheaply
Recommend scheduling a short discussion covering Gaps 5, 6, 11, 12, 13 (collection target, sales target, "significant change" thresholds, sales-opportunity definition, department-comparison feasibility) plus the Gap 8 identity policy decision from step 0. These are independent, low-effort decisions that unlock C1, C3, C5, C6, C7, C8, F4, F5, B2 for a future phase once answered — do not build any of them speculatively before the conversation happens.

### 6. Notification batch: F1–F3, F6
Once F1's small delivery-parameter decision is made (who/when/what channel for the MD daily briefing), build all four together — same Kill-Switch-gated pattern, same infrastructure, all using fully real, already-computed data.

### 7. Voice batch: I1, I2
New deterministic intents for specific stock queries and context-aware follow-up commands — no new backend calculation required, pure extension of the existing deterministic matcher.

## Explicitly NOT recommended for Phase 12

- Anything from Priority C (needs new data collection) — building these now would mean fabricating the missing figures.
- Anything from Priority D (D7 customer risk summary, I5 direct-execution voice actions, further extension of D1/D2/D3/D5) — these carry real fabrication/safety risk as identified in this audit.
- Any feature requiring accumulated daily-snapshot history (B1's full maturity, B8's trend component, E2's extended-metric version, E6 anomaly detection) — these need real elapsed time with the existing snapshot job running, not more code. Recommend simply confirming operational commitment to server uptime rather than scheduling dev work for these.
- Routing anything through the Approval Engine as its first real production use, until step 0's identity-risk review and the MD conversation in step 5 are both done — introducing a first-ever real caller of a previously test-only system alongside other new work compounds integration risk unnecessarily.

## Why this order

This sequence maximizes value delivered per unit of new risk: steps 1-4 use only code and data that already exist and are already labeled correctly, step 5 is pure business conversation with no engineering risk, and steps 6-7 are small, well-understood extensions of infrastructure already hardened in Phase 10.1 (Kill Switch, deterministic voice matching). Nothing in this recommended scope touches the OutstandingAgent authority, fabricates a target/threshold/score, or requires new master data collection — all of which the user's explicit constraints for this project prohibit doing speculatively.

Waiting for explicit approval before starting Phase 12 or any of the above.
