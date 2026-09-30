# Phase 13 — Known Limitations

## 1. Customer identity remains genuinely unresolved

This is not a limitation of this phase's work so much as the central finding of it: no safe, general solution exists today, and none was built. Every feature that would benefit from reliable cross-source customer identity (Customer 360 extensions, quotation/visit history integration, a composite risk score, lost-customer detection across sources) remains blocked exactly as it was after Phase 12, pending one of the three preconditions listed in `PHASE13_CUSTOMER_IDENTITY_ARCHITECTURE.md` (a data-entry process change, a consistently-captured identifier, or a committed manual-curation process).

## 2. 11 business rules remain undecided

`PHASE13_MD_DECISION_QUESTIONS.md` lists 10 (a slightly condensed, MD-facing version of the 11 technical items in `PHASE13_BUSINESS_RULES_AUDIT.md`). None can be implemented until the MD answers. Some (reorder quantity, customer risk score) already have a safe fallback in place today (the existing STRONG/WEAK candidate list; the existing aging-based risk flag) — declining to answer these leaves a fully functional feature in place, not a gap.

## 3. Express test coverage is a first slice, not comprehensive

34 tests cover the 8 Priority A candidates identified by the audit — the highest-value, most security-relevant surface. ~31 of the 39 total route files remain untested, though the audit found these are almost all thin proxies (auth/role check → forward to FastAPI → return as-is) whose only meaningful logic is already exercised by the two proxy-route examples tested this phase (`stock.routes.ts`, `notifications.routes.ts`). Building out full route coverage was deliberately deferred, per the explicit instruction not to attempt every route in one phase.

## 4. `src/index.ts` still cannot be tested directly

The structural finding that `index.ts` starts real cron schedulers and binds a real port at import time means no test in this phase (or, without a refactor, any future phase) can verify the actual startup sequence, route-mounting order, or top-level middleware stack (`helmet()`, the global rate limiter, cookie parsing) as a single integration test. Each piece was instead tested in isolation (individual routers mounted into throwaway apps). A future, explicitly-scoped refactor to export `app` separately from the `listen()`/scheduler-start call (guarded by `require.main === module`) would close this gap, but was not attempted this phase since it would touch production startup code — out of bounds for a "no production behavior change" test-infrastructure phase.

## 5. `services/cache.ts`'s module-level singleton could cause test interference at larger scale

The audit flagged that the in-memory cache `Map` persists across test cases within the same process. The one test that exercises it (`routes.alerts-cache-scoping.test.ts`) uses unique-enough keys (role-scoped, and the only test file touching this route) to avoid collision, but a future phase adding more cache-touching tests should either use distinct cache-key prefixes per test or add an explicit reset hook — none exists today, and none was added this phase (would require a production code change).

## 6. GST as a partial signal was evaluated and explicitly not pursued

Option B (use GST where available) was evaluated and rejected for now (only 36% populated in the one source that has it) — but if quotation GST capture became more consistent over time, this could eventually become a legitimate supplementary signal for that subset of customers specifically. Not tracked as an open action item — noted here only so a future audit doesn't need to re-derive this reasoning from scratch.
