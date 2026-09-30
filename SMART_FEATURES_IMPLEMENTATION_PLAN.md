# Smart Features Implementation Plan

This plan is derived entirely from the 6 companion audit documents (`SMART_FEATURES_ARCHITECTURE_AUDIT.md`, `SMART_STOCK_DATA_AUDIT.md`, `OUTSTANDING_INTELLIGENCE_AUDIT.md`, `SMART_QUOTATION_AUDIT.md`, `VOICE_COMMAND_ARCHITECTURE.md`, `AUTOMATION_OPPORTUNITY_MATRIX.md`). It is a plan only — **no implementation has begun.** Per-feature fields follow the exact structure requested.

---

## Feature 1 — Daily Business Intelligence (composed from existing agents)

- **Existing infrastructure reused:** `SalesIntelligenceAgent`, `OutstandingAgent`, `InventoryAgent`, `BusinessMonitoringAgent`, `MultiAgentOrchestrator`/`ReliableAgentDispatcher`, Daily Briefing's existing LLM explanation layer.
- **New code required:** a composition layer (new page section or new lightweight endpoint) that dispatches the 4 agents above together and renders their combined output; no new agent logic.
- **Backend changes required:** No, for everything except "changes since yesterday" (see Feature 3).
- **Data source:** Existing Excel (sales, stock) + `smart_accounts.py` (outstanding) — all already-authoritative sources.
- **Data authority:** Inherits each underlying agent's existing REAL/HEURISTIC/STALE labels unchanged.
- **Automation level:** A (fully automatic detection/composition; read-only).
- **Risk level:** Low.
- **Required human approval:** None — pure read/compose, no `SafeActionType` involved.
- **Estimated complexity:** Low.
- **Testing requirements:** Verify combined output matches each agent's already-tested standalone output; confirm role-gating matches the most restrictive of the composed agents' intended audiences (likely `md`, matching existing Intelligence pages).

---

## Feature 2 — Smart Quotation: Duplicate-Check Extension

- **Existing infrastructure reused:** `dataEntry.routes.ts`'s `check-duplicate/{sales,billing,tender}` pattern and its FastAPI `/data-entry/check-duplicate/*` counterparts.
- **New code required:** One new Express route + one new FastAPI route, `check-duplicate/quotation`, following the identical existing shape (e.g., same client + same item set within the same day).
- **Backend changes required:** Yes — new, additive endpoints only; no change to `/generate`'s GST/PF/total logic.
- **Data source:** Existing `quote_log.json`.
- **Data authority:** REAL — reads existing, already-authoritative quote history.
- **Automation level:** C (notification only — warns before the human clicks Generate; never blocks or auto-cancels).
- **Risk level:** Low.
- **Required human approval:** None — a warning, not an executed action.
- **Estimated complexity:** Low–Medium (mirrors an existing, working pattern almost exactly).
- **Testing requirements:** Reproduce a genuine duplicate scenario against real `quote_log.json` data; regression-test that `/generate` itself is untouched.

---

## Feature 3 — Daily Outstanding & Stock Snapshot History (new infrastructure)

- **Existing infrastructure reused:** `smart_accounts.calculate_outstanding_analysis()`, `utils/stock_loader.py::get_stock_summary()`, the existing once-daily cadence already established by `server/src/services/scheduler.ts`'s `dailyAlertCheck`/`eveningSummary` jobs.
- **New code required:** A new persisted snapshot store (one row/day: outstanding total + aging buckets, stock summary counts) and one new write call from an existing daily job (or a new dedicated one).
- **Backend changes required:** Yes — purely additive; never mutates any existing business file.
- **Data source:** Existing authoritative sources, captured once/day going forward.
- **Data authority:** REAL, but historical depth starts at zero on the day this ships — "changes since yesterday" must show `DATA NOT AVAILABLE` until at least 2 days of real snapshots exist. Never backfill fabricated history.
- **Automation level:** A (fully automatic — pure additive read-only recording).
- **Risk level:** Low.
- **Required human approval:** None for the snapshot write itself; recommend `md` sign-off simply because it is a new standing scheduled job, not because the action itself is risky.
- **Estimated complexity:** Medium (new storage + scheduling wiring + two agents' `TREND_ANALYSIS`/"since yesterday" logic updated to consume it once available).
- **Testing requirements:** Verify snapshot writes are idempotent per day (no duplicate rows on job retry); verify `TREND_ANALYSIS` correctly returns `DATA_NOT_AVAILABLE` until ≥2 real days exist, then correctly computes a real delta.

---

## Feature 4 — Voice Command System (6 fixed commands)

- **Existing infrastructure reused:** Browser `SpeechRecognition`/`speechSynthesis` APIs, existing pages/routes for all 6 target commands, existing `RequireRole` gates and `lib/domain/roles.ts` arrays.
- **New code required:** Client-side intent matcher (fixed keyword/phrase → route mapping), mic UI affordance, feature-detection/fallback UI.
- **Backend changes required:** No.
- **Data source:** N/A (navigation/composition layer only).
- **Data authority:** N/A — inherits whatever the target page already discloses.
- **Automation level:** Not applicable to the A/B/C/D approval taxonomy — it never executes a `SafeActionType`; "create quotation" only navigates to/pre-fills the existing human-submitted form.
- **Risk level:** Low (read/navigation) for 5 commands; Low–Medium for "create quotation" only insofar as UI confusion risk, not data risk, since submission still requires the existing explicit human click.
- **Required human approval:** None for the voice layer itself; the target action ("create quotation") already requires its own existing human confirmation regardless of voice.
- **Estimated complexity:** Medium (browser API integration + intent matching + role re-checks).
- **Testing requirements:** Cross-browser feature-detection behavior (Chrome/Edge supported, Firefox gracefully degraded); role-gating verified per command against each target page's actual allowed roles.

---

## Feature 5 — Personalized Voice Welcome

- **Existing infrastructure reused:** Authenticated user's existing `name` field (already real, per-user, confirmed in `users.json`).
- **New code required:** Voice selection logic (`en-IN` preferred, `en-*` fallback, default fallback), greeting text templating from `user.name`, new opt-in preference toggle.
- **Backend changes required:** No — this is a client-side/localStorage feature only.
- **Data source:** Existing authenticated user object.
- **Data authority:** REAL (name comes from the real user record); voice availability is a browser capability, not a data-quality question.
- **Automation level:** N/A — a UI convenience, not a `SafeActionType`.
- **Risk level:** Low.
- **Required human approval:** None; must default to **off** until the user opts in.
- **Estimated complexity:** Low.
- **Testing requirements:** Verify no hardcoded name anywhere; verify graceful fallback when no `en-IN` voice is installed; verify the toggle persists and defaults off for a new user.

---

## Feature 6 — Automation Opportunities: Wiring Detection → Approval → Safe Action for Business Risk Findings

- **Existing infrastructure reused:** The full existing chain — `event_router.py`, `MultiAgentOrchestrator`, `ApprovalEngine`, `SafeActionExecutor`, kill switch, `automation_status.py`.
- **New code required:** A scheduled trigger (`SCHEDULED_EVENT` with an explicit `agents` payload, since generic triggers have no default agent list) that runs `BusinessMonitoringAgent` + the relevant domain agent on a cadence, and surfaces any resulting `ApprovalCandidate` in the existing Approvals page (already built — Batch/Phase prior to this audit).
- **Backend changes required:** Yes — a new scheduled call site; no change to the approval/safe-action framework itself, which is already complete.
- **Data source:** Existing agents, unchanged.
- **Data authority:** Inherits each agent's existing labels.
- **Automation level:** A for detection, B for any resulting internal-task/report creation (enforced structurally, not by convention).
- **Risk level:** Low — the framework already forbids the risky action classes (`PAYMENTS`, `TALLY_WRITES`, etc.) by construction.
- **Required human approval:** Yes, for any `SafeActionType` execution — this is non-negotiable per the existing `ApprovalEngine`/`SafeActionExecutor` design.
- **Estimated complexity:** Medium.
- **Testing requirements:** Confirm the kill switch, when active, blocks this scheduled trigger exactly as it blocks manual/test triggers; confirm a HIGH/CRITICAL finding produces exactly one `ApprovalCandidate`, not a duplicate, on repeated scheduled runs of the same underlying condition.

---

## Explicitly out of scope / requires a separate user decision before any design work

- **Migrating the 3 existing `scheduler.ts` cron jobs into the agent_core kill-switch/approval framework.** This is the one item in this entire audit that touches already-running production automation. It is higher complexity and higher risk than anything above precisely because it changes the gating of something that already sends real messages today, not because the destination framework is unsafe. Recommend the user explicitly decide whether to migrate, leave as-is with the gap documented, or partially migrate — do not proceed on this one without that decision.
- **Any Smart Quotation discount feature.** Per `SMART_QUOTATION_AUDIT.md` §3, this is new business logic (no existing discount calculation exists to automate), and should be scoped as its own explicit request, separate from "automating existing calculations."

---

## Prioritized Smart Features Roadmap

1. **Feature 1 — Daily Business Intelligence composition.** Lowest risk, zero backend change, immediate value, validates the composition pattern for everything after it.
2. **Feature 2 — Smart Quotation duplicate-check.** Mirrors an already-proven pattern almost exactly; low complexity, low risk, clear user-facing value.
3. **Feature 3 — Daily snapshot history.** Unlocks real "changes since yesterday" for both Outstanding and Daily Business Intelligence at once — build once, both features benefit; must ship before any UI promises a "since yesterday" figure.
4. **Feature 4 — Voice Command System.** Frontend-only, no backend risk, but depends on nothing above — could be built in parallel with 1–3 if the user prefers.
5. **Feature 5 — Personalized Voice Welcome.** Trivial once Feature 4's browser-capability groundwork (voice list handling) exists; natural follow-on, not a prerequisite for anything else.
6. **Feature 6 — Automated detection → approval wiring for business risk findings.** Do this after 1–3 are stable, since it depends on the same agents and benefits from the daily snapshot data existing first (a "changes since yesterday" signal is a much stronger trigger condition than a single-point-in-time threshold).
7. **Scheduler migration decision (out-of-scope item above).** Deliberately last, and only with explicit user sign-off — it is the only item here that touches already-live production automation behavior.

STOP — this plan is presented for review only. No implementation should begin until the user has reviewed all 7 documents and explicitly approves a starting point.
