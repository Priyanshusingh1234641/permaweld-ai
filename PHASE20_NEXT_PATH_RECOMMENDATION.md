# Phase 20, Part D — Next Real Feature Path

## The four paths, evaluated against this phase's actual findings

**PATH A — MD provides Priority 1 decisions → implement unlocked features.**
Evidence for: 5 of 10 decisions (significant-change threshold, sales target, collection target, repeat/new customer definition, lost-customer window) need only a short conversation — real data already exists for every one, per `PHASE20_MD_FEATURE_UNLOCK_MATRIX.md`. This is the same conclusion Phase 11 reached (recommending exactly this batch) and Phase 19 reconfirmed; nothing has changed to make it less true. Cost: low (a conversation, then well-scoped implementation). Value: unlocks 5 real, useful features (C1, C3, C5, C6, C7) immediately.

**PATH B — Deploy/run continuously → accumulate real snapshots.**
Evidence for: this phase's own audit (`PHASE20_PRODUCTION_SCHEDULER_READINESS.md`) confirms the mechanism is genuinely correct and ready — the only thing missing is elapsed time with the process actually running. Zero snapshots exist after ~2 months specifically because the server has never run continuously in this environment. Cost: near-zero engineering (the code needs no changes — see the one caveat below), but requires an actual operational commitment (someone/something keeps a server process alive with cwd=`fastapi_service/`) and calendar time (days-to-weeks before B1/B8/E2/E6 become meaningfully useful, not just possible). Value: unlocks an entire category of features (trend detection, anomaly detection, day-over-day comparison at full fidelity) that no code change can substitute for.

**PATH C — Connect real browser automation → complete responsive/mobile testing.**
Evidence: unchanged across Phases 15-18 (`claude-in-chrome` has not been available at any check this entire project). This phase did not re-check it, since Phase 20's explicit scope is MD-decision readiness and production readiness, not responsive testing — re-litigating this would itself violate the "do not start another audit-only phase repeating [prior audits]" instruction. Cost/value: entirely dependent on an external tooling connection outside this session's control; no further engineering audit will change the answer.

**PATH D — Combination.**

## Recommendation: **Path D, specifically A + B run in parallel, with C picked up opportunistically**

**Reasoning, evidence-based:**
1. **A and B are not competing for the same resource.** A needs an MD conversation (calendar time from the business side); B needs an operational commitment (calendar time from whoever runs infrastructure) plus zero further engineering. Neither blocks the other, and neither requires a new development phase to *start* — A can begin the moment a decision is given; B can begin the moment someone deploys the existing, already-correct code with the one documented caveat (cwd=`fastapi_service/`).
2. **B has the best value-to-engineering-cost ratio of anything found across Phases 11-20.** The code already exists, is already tested, and needs zero changes — the only "action" is operational (keep a process running). Every phase since Phase 11 has independently re-confirmed this same conclusion; the fact remains true and the case for it has only gotten stronger with each re-confirmation.
3. **A's Priority 1 batch is the single highest-value MD conversation available** — 5 features unlocked from one short conversation, all using data that already exists, none requiring new master-data collection.
4. **C cannot be advanced from this side.** It depends entirely on an external tool connection; recommending it as "the next thing to do" would just repeat Phase 15-18's identical, unproductive audit-only cycle. It should be picked up the moment it becomes available, not scheduled as a phase.
5. **Do not start Path B by having this session run a server continuously.** This session should not attempt to itself become "the production deployment" — that would blur the line between an engineering audit and an actual operational commitment the user (or their infrastructure team) needs to make deliberately, with awareness of the cwd/CORS/env-var requirements this phase documented.

## What this means concretely

- **Immediate, zero-engineering action available to the user right now**: deploy the existing application (following `PHASE20_DEPLOYMENT_READINESS_CHECKLIST.md`) so the clock starts on snapshot accumulation. No phase, no code change, no approval needed for this — it's an operational decision.
- **Immediate, low-effort action available to the user right now**: have the short MD conversation covering the 5 Priority 1 decisions. The moment any of them is answered, implementation can start in a future phase scoped to exactly that decision.
- **Nothing to do on Path C from this side** until browser tooling connects.
