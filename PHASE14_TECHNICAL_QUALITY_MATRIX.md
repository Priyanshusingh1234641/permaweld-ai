# Phase 14 — Technical Quality Matrix

Every remaining technical issue from `PHASE10_FINAL_AUDIT_REPORT.md`, `PHASE10_SECURITY_AND_PRODUCTION_READINESS.md`, `PHASE10_1_SECURITY_FIX_REPORT.md`, and `PHASE13_KNOWN_LIMITATIONS.md`, re-classified and resolved where Category A.

| # | Issue | Source | Classification | Status this phase |
|---|---|---|---|---|
| 1 | No duplicate-process guard on cron jobs (same machine) | Phase 10 finding #4 | **A — safe technical improvement now** | **Fixed** — `schedulerLock.ts`, live-verified with 3 real process instances. See `PHASE14_SCHEDULER_SAFETY_AUDIT.md`. |
| 1b | No duplicate-process guard across multiple servers/hosts | Phase 10 finding #4 (the part same-machine locking cannot reach) | **D — acceptable limitation** | Not solved — explicitly out of scope (no distributed locking was built or claimed). Documented. |
| 2 | `requireMd()` redefined identically in 4 route files | Phase 10 finding #5 | **A — safe technical improvement now** | **Fixed** — consolidated into a single shared `middleware/auth.ts` export, verified byte-identical behavior (same status code, same JSON message) via a new unit test and the full existing Express suite passing unchanged. |
| 3 | Legacy unsalted-SHA256 password path | Phase 10 finding #6 | **D — acceptable limitation** | Not touched. Already structurally gated (`mustReset` forces migration before a session is issued); removing the path entirely would be a user-account-migration decision, not a pure technical fix, and no evidence exists this phase of any account still needing it. |
| 4 | No server-side JWT invalidation on logout | Phase 10 finding #7 | **D — acceptable limitation** | Not touched. Standard short-lived-JWT tradeoff (15-minute access token); the longer-lived refresh cookie is already invalidated on logout. |
| 5 | Backup restore not live-tested | Phase 10 finding #8 | Resolved already | Closed in Phase 10.1 (isolated sandbox test with real assertions) — not open, not re-touched. |
| 6 | `index.ts` cannot be imported/tested; starts real schedulers as a side effect of import | Phase 13 Known Limitation #4 | **A — safe technical improvement now** | **Fixed** — the `app.ts`/`index.ts` split. See `PHASE14_EXPRESS_ARCHITECTURE_AUDIT.md`. |
| 7 | `services/cache.ts`'s module-level singleton could cause test interference across cases | Phase 13 Known Limitation #5 | **A — safe technical improvement now** | **Fixed** — added `resetCache()`, a test-only additive export with zero production behavior change, plus a regression test for it and the existing `getOrSet`/`invalidate` behavior. |
| 8 | Express test coverage is a first slice (34 tests), not comprehensive | Phase 13 Known Limitation #3 | **A, partially — improved, not completed** | Expanded to 68 tests (Phase 14 added 21 full-app integration tests, 3 `requireMd` tests, 3 cache tests, 7 scheduler-lock tests). Full coverage of all 39 route files remains **D — acceptable limitation** (deliberately bounded scope; the untested ~29 files are thin proxies already represented by tested examples). |
| 9 | GST as a partial customer-identity signal, evaluated and not pursued | Phase 13 Known Limitation #6 | **C — needs business/process decision** | Not a technical issue — belongs to Track A (Customer Identity), not re-addressed here; unchanged since Phase 13. |
| 10 | Customer identity (cross-source matching) unresolved | Phase 13 | **C — needs business/process decision** | Explicitly out of this phase's scope per the user's own stated decision ("Do NOT implement cross-source customer matching"). Unchanged. |
| 11 | 11 business-rule features awaiting MD decision | Phase 13 | **C — needs business decision** | Explicitly out of this phase's scope per the user's own stated decision. Unchanged — `PHASE13_MD_DECISION_QUESTIONS.md` remains the pending artifact. |

## Summary

- **Category A, implemented this phase**: 4 items (same-machine duplicate-scheduler guard, `requireMd()` consolidation, `index.ts` testability split, cache test-isolation helper), plus a partial fifth (Express test coverage expansion).
- **Category C, correctly left untouched**: 3 items, all explicitly out of scope per the user's own standing decisions from Phase 13.
- **Category D, acceptable limitations, documented and left alone**: 4 items (multi-server locking, legacy password path, JWT logout invalidation, full route-by-route test coverage).
- **Already resolved in a prior phase**: 1 item (backup restore testing, Phase 10.1).

No Category B item was identified this phase (nothing required a pure architecture decision without already fitting cleanly into A, C, or D above).
