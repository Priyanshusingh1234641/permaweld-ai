# Phase 14 — Known Limitations

## 1. The scheduler lock is same-machine only, not distributed

`schedulerLock.ts` prevents two processes on the SAME machine from both starting the 3 real cron schedulers. It provides zero coordination across multiple separate hosts. A genuine multi-server deployment would need a real distributed-locking solution (e.g. a database row lock, Redis, or similar) — explicitly not built this phase, per instruction.

## 2. Graceful lock cleanup could not be verified reliably on Windows

`process.on("exit")`'s lock-release handler could not be confirmed to fire when a process is stopped the way this project's own tooling stops it on this Windows environment (`taskkill` without `/F` was refused by the OS for this class of child process, forcing a hard kill that graceful handlers don't reliably see). The stale-lock reclaim path (a fresh process detecting a dead PID and safely taking over) is the mechanism that actually matters in practice here, and it is verified working via live test. Real production deployments on Linux, where graceful `SIGTERM` handling is standard, would likely see cleaner lock release than observed in this dev environment.

## 3. Express test coverage remains a bounded slice

68 tests now cover authentication, authorization, CORS, rate limiting, error handling, the Kill-Switch scheduler gate, the scheduler lock, cache behavior, and 4 representative routes (2 security-critical, 2 Smart-Feature-proxy examples). The remaining ~29 of 39 route files are untested individually — the audit found these are thin proxies sharing the same pattern already exercised by the tested examples, so this was a deliberate scope decision, not an oversight, consistent with the explicit instruction not to attempt every route in one phase.

## 4. `requireMd()` consolidation did not touch the pre-existing router-wide/per-route redundancy in `backup.routes.ts`

That file has both a router-wide `requireRole("md")` and the (now-shared) per-route `requireMd` — the router-wide gate always fires first, making the per-route one currently unreachable for rejection purposes. This redundancy predates this phase (noted as cosmetic and out-of-scope back in Phase 10.1) and remains exactly as it was; only the duplicate *definition* of `requireMd` was consolidated, not this separate redundancy.

## 5. No new rule-free smart feature was shipped this phase

Per `PHASE14_RULE_FREE_FEATURE_AUDIT.md`, every remaining candidate was found either already live, blocked on real elapsed time, inconsistent with established automation caution, or requiring a genuine architecture extension. This is not a gap to "fix" — it is the accurate result of a real audit — but is noted here so a future phase doesn't need to re-derive the same reasoning from scratch before revisiting F2/F3/F6 or I1/I2.

## 6. Categories C and D items remain exactly as they were

Customer identity (Track A, Phase 13), the 11 pending MD-decision business rules (Phase 13), the legacy SHA-256 password path, JWT logout invalidation, and multi-server locking are all unchanged — none was in this phase's scope, and none was silently converted into a heuristic or default.
