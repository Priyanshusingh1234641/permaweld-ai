# Phase 11 — Smart Feature Roadmap

Companion to `PHASE11_FUTURE_FEATURES_AUDIT.md` (full evidence) and `PHASE11_DATA_READINESS_MATRIX.md` (per-feature table). 52 candidate features were investigated across sections A-I of the audit brief. This document sorts them into the four required priority categories and gives a recommended build order within Priority A.

**Important framing note**: 7 of the 52 candidates (A7, A8, B6, B7, E3, E5, I3) turned out to be **already built and live** during this audit — they are listed under Priority A for completeness but should not be scheduled as new work; at most they need better surfacing/visibility. A6, F1's content, and G1 are **already implemented but not yet wired into a live surface** — genuinely "ready now," but real (small) integration work remains.

---

## PRIORITY A — HIGH VALUE + READY NOW
*Can be built safely using existing real data, with no missing business rule and no new data collection required.*

| # | Feature | What's actually left to do |
|---|---|---|
| A7 | Fast-moving product intelligence | Nothing — already live. |
| A8 | No recent movement alerts | Nothing — already live. |
| B6 | Follow-up priority recommendations | Nothing — already live; consider more prominent UI surfacing. |
| B7 | Collection ageing intelligence | Nothing — already live; consider more prominent UI surfacing. |
| E3 | Areas requiring management attention | Nothing — already live. |
| E5 | Data quality warnings | Nothing — already live. |
| I3 | Role-aware "what needs my attention" voice queries | Nothing — already live. |
| A6 | Purchase/reorder suggestions (candidate list) | Wire `REORDER_RECOMMENDATIONS` into `stock_intelligence_service.py`'s live mode list and surface on `/stock-intelligence`. |
| A4 | Dispatch-based consumption trends | New time-bucketed aggregation over already-loaded real dispatch data. No rule needed. |
| B1 | Daily collection progress | No code/rule blocker — needs the existing 7am snapshot job to keep running for real days to accumulate comparison history. |
| B8 | MD daily collection briefing | Compose from B6+B7 (real, ready) now; disclose the trend component as "insufficient history yet" until B1 resolves. |
| C4 | Product sales trends | New trend view over already-loaded real sales data, direct extension of `_product_analysis`. |
| E1 | Top 5 business risks today | Trivial extension — change existing `.slice(0,3)` to `.slice(0,5)`. |
| E2 | Biggest changes since yesterday (existing 4 metrics) | No code/rule blocker — same operational wait as B1. |
| F1 | Daily MD briefing (as a sent notification) | Content ready (`build_daily_briefing()`); needs one small delivery-parameter decision (recipient/schedule/channel) before the send job is built. |
| F2 | Critical outstanding alert | **DONE (Phase 61)** — see `PHASE61_COMPLETION_REPORT.md`. The existing hourly alert-observation job now sends one Kill-Switch-gated email via the existing `AlertAgent` when a CRITICAL-severity outstanding alert newly appears/reactivates. |
| F3 | Critical stock alert | **DONE (Phase 61)** — same mechanism as F2 (not a separate check; the existing observation job already covers both `outstanding` and `stock` categories uniformly). |
| F6 | Data quality alert | **Still open.** `data_quality` is explicitly excluded from the lifecycle-tracked categories (Phase 9 Decision 2 — see `ALERT_LIFECYCLE_ARCHITECTURE.md`), so Phase 61's new/reactivated-detection mechanism does not cover it yet. Closing this would need either lifting that exclusion (a Phase-9 architectural decision, not Phase 61's to reverse unilaterally) or a separate, smaller check — not bundled into Phase 61 to keep it narrowly scoped. |
| G1 | Standalone recommendation feed | Expose the existing real `build_daily_briefing()` composition as its own page/API — no new business logic. |
| I1 | Specific stock voice queries | New deterministic intent using the existing `GET /stock/products/:name` endpoint. |
| I2 | Follow-up/context-aware voice commands | **DONE (Phase 63)** — see `PHASE63_COMPLETION_REPORT.md`. Bounded, deterministic conversational history (last 5 turns) is now threaded through both the text Ask Business AI panel and voice, so "and what about last month?"-style follow-ups resolve the customer/date/period the previous turn established — no new session store, reuses each surface's own existing ephemeral turn history. |
| I6 | Continuous (hands-free) voice conversation mode | **DONE (Phase 62)** — see `PHASE62_COMPLETION_REPORT.md`. Not one of the original 52 audited candidates; added as a UX layer on top of the existing I1-I3 voice pipeline (continuous listening, turn-taking, barge-in, mute/end controls, bounded reconnect) — no new chat/agent backend, no new persistence. |
| I7 | Payment collection / cash-flow questions via the AI assistant | **DONE (Phase 63)** — see `PHASE63_COMPLETION_REPORT.md`. Not one of the original 52 candidates; closes a real gap where Phase 59's Payment Collection Intelligence & Cash Flow Monitoring (near-term cash visibility, recorded receipts) had no path into the AI assistant at all — new `get_collection_intelligence` tool, md/desk3-gated, answers "which invoices are overdue" / "what payments were received." The same phase also attached honest data-source-freshness citations (reusing the existing Phase 55 freshness store) to the outstanding/sales/stock/collection tool outputs, so answers can say when the underlying data was last confirmed current. |
| I8 | Automation Center: full scheduled-job visibility | **DONE (Phase 63)** — see `PHASE63_COMPLETION_REPORT.md`. Not one of the original 52 candidates. Audit found 5 of this server's 8 registered cron schedulers (alert observation, data ingestion, daily report, quotation follow-up, collection follow-up) had a correct, working status function that no route ever imported — real, already-running jobs with no visible status anywhere. New read-only aggregation endpoint + an Automation Center "Scheduled Jobs" section surface all 8; no new scheduler, no new store. |
| I9 | Automation Center: per-job pause/resume, manual run-now, run history, and voice/chat control | **DONE (Phase 64)** — see `PHASE64_COMPLETION_REPORT.md`. Not one of the original 52 candidates. Adds the one piece of state Phase 63's read-only view was still missing: `agent_core/operations/automation_config.py` (MD-only, per-job enable/disable, checked by every one of the 10 jobs — the 3 "core" scheduler.ts jobs plus the 7 single-job schedulers — inside its own run function, so a disabled job cannot run via cron, manual Run Now, or voice/chat). The Automation Center UI gained a real pause/resume toggle, a "Run now" button, and a run-history view per job, all confirm-gated and wired to real backend routes. Claude's own tool registry gained `get_automation_status` (read-only) and `control_automation` — the one deliberate, confirm-gated exception to this app's "every AI tool is read-only" invariant (see that report's §6 for the full reasoning and the regression-guard tests that now lock in its exact boundary). `control_automation`'s manual run-now is only available for the 6 of 10 jobs whose entire real work is a pure, email-free Python call (snapshot, Tally ingestion, alert observation, data ingestion, quotation follow-up, collection follow-up) — the 3 core jobs and the daily report all end in a real notification send and are honestly declined from voice/chat, staying Automation-Center-only, consistent with this phase's "no email integration" scope. |
| I10 | Proactive business-change insights (outstanding/stock), forecasting wired into chat/voice, customer inactivity + purchasing-trend classification, AI decision-support framing | **DONE (Phase 65)** — see `PHASE65_COMPLETION_REPORT.md`. Not one of the original 52 candidates. Found and fixed a real, live data-integrity bug along the way: `agent_core/snapshots/daily_snapshot_store.py` had the same cwd-relative-path defect Phase 45 already fixed once for `customer_identity/store.py` — real daily snapshots were being captured into `fastapi_service/data/agent_reports/` instead of the repo-root `data/agent_reports/` every reader actually consults; anchored the same way, real orphaned snapshot data recovered. New: `get_forecast` Claude tool (thin wire-up of the already-built, already-tested `ForecastingAgent` — zero new forecasting logic, it was simply unreachable from chat/voice before this phase); outstanding/stock day-over-day change insights (`business_intelligence/service.py::_snapshot_change_insights`, reusing the existing `build_daily_comparison()` and the sales insight's own `_make_insight`/stable-ID machinery — additive to the existing `management_business_intelligence()` aggregation, no new scheduler); a documented customer inactivity threshold (`CUSTOMER_INACTIVITY_DAYS=90`) and purchasing-frequency trend classification (reusing the existing `DISPATCH_TREND_MIN_EVENTS`/`DISPATCH_TREND_CHANGE_PERCENT` thresholds and method), surfaced as a new `activity_classification` field on the existing `get_customer_360` tool; and a decision-support + "Sir"/polite-Indian-English tone addition to the system prompt, built on top of the existing OBSERVED FACT/REASONABLE INTERPRETATION/UNKNOWN CAUSE framework rather than a new reasoning pipeline. Deliberately deferred: extending the Phase 57 PDF/email daily report itself with pending-approvals/follow-up-task sections — a genuine, documented gap, but judged out of this phase's scope given the risk of touching the production PDF/email pipeline without a specific request to do so; `management_business_intelligence()` and `get_automation_status` already give Claude (and therefore chat/voice) access to the same information today. |
| I11 | AI Memory & Continuous Learning Foundation — consent-based text/voice conversation memory, communication preferences, and a curated learning-dataset/evaluation foundation | **DONE (Phase 66)** — see `PHASE66_COMPLETION_REPORT.md`. Not one of the original 52 candidates. Genuinely new: no backend conversation-history persistence existed anywhere before this phase (Phase 63's "memory" was purely client-held, resent fresh each request). New `agent_core/memory/` package: `consent_store.py` (per-user opt-in, fails CLOSED — the deliberate opposite of `automation_config.py`'s fail-open default), `conversation_memory_store.py` (ONE unified store for text and voice turns, consent-gated at two layers, bounded, retention-pruned, per-user-isolated — the first store in this codebase to need genuine per-individual-user row isolation, not just role gating), `preferences_store.py` (confirmed-vs-inferred preferences behind a closed key allowlist that structurally forbids storing any sensitive personal attribute). Two new read-only Claude tools (`get_conversation_memory`, `get_preferences`), both self-scoped by username with no "whose data" argument at all; retrieved memory flows through the existing tool_result-is-untrusted-data channel, with an explicit new system-prompt sentence naming it. Saving hooks into the ONE existing shared entrypoint (`ask_business_question()`, already used by both text and voice since Phase 52/63) — zero changes to the voice recognition/reconnect/mute/barge-in pipeline itself. Part 5 (learning foundation) extends, not duplicates, the substantial pre-existing pipeline this phase's audit found (`llm/feedback.py`, `llm/dataset.py`, `llm/evaluation.py`, and `learning/model_registry.py` — which already provides append-only model versioning, evaluation-vs-baseline, and explicit MD-only activation with zero auto-training): new `agent_core/learning/example_proposals.py` (propose/approve/reject/delete lifecycle for candidate training examples, deliberately named to avoid colliding with the pre-existing, differently-shaped Phase 35 `/learning/training-candidates` export) and `dataset_snapshots.py` (versioned, append-only snapshots built ONLY from approved proposals). Found, flagged, NOT fixed (out of this phase's scope): three more pre-existing files (`evidence_store.py`, `model_registry.py`, `learning/observations.py`) still have the same cwd-relative-path defect Phase 45/65 each already fixed once elsewhere. **Phase 67** built the previously-deferred frontend for Part 5 (a new `/learning-review` page: training-example proposal review queue with approve/reject/delete, a read-only dataset-snapshot view, and a read-only model-version view with real evaluation results — no activation control anywhere) and a "Propose as training example" action on the existing `/ai-memory` page's saved-memory list, plus a final integration/security audit across the AI memory, learning, voice, business-assistant, automation, RBAC, and Kill Switch systems. Two small, additive backend lookups were added to support reviewing a proposal's actual source content and to surface each model version's existing evaluation results over HTTP — no new write-capable surface beyond what Part 5 already had, no automatic model activation or training added. See `PHASE67_COMPLETION_REPORT.md`. |

**Recommended build order within Priority A** (value vs. effort, dependencies respected):
1. Wire A6 (reorder suggestions) into the live stock-intelligence surface — highest value, smallest effort, code already exists.
2. Ship G1 (standalone recommendation feed) — same reasoning, real compose function exists.
3. Build A4 (consumption trends) and C4 (product sales trends) — pure arithmetic on real, already-loaded data.
4. Extend E1 to 5 items — near-zero effort.
5. Decide F1's delivery parameters, then build F1/F2/F3/F6 together as one small notification-scheduling batch (same Kill-Switch pattern, same infra).
6. Confirm operational commitment to keep the 7am snapshot job running uninterrupted so B1/B8/E2 mature naturally — track separately as an operations item, not a dev task.
7. I1/I2 as a small voice-system batch once the above data endpoints exist.

---

## PRIORITY B — HIGH VALUE BUT NEEDS BUSINESS RULE
*Data exists (or is close to existing); a business decision, threshold, definition, or target is the only blocker.*

| # | Feature | What decision is needed, and from whom |
|---|---|---|
| A3 | Stock shortage prediction | MD/desk4: acceptable staleness-disclosure standard, or wait for fresher dispatch data. |
| B2 | Collection target vs actual | MD: a real collection target figure/period. |
| C1 | Monthly sales target vs actual | MD: a real sales target figure/period. |
| C3 | Customer growth/decline | MD: a "significant" change threshold. |
| C5 | Lost customer detection | MD: the exact silence window (trailing 12 months vs. fiscal-year boundary). |
| C6 | Repeat customer analysis | MD: confirm the "repeat" definition (≥2 years vs. ≥2 transactions). |
| C7 | New customer analysis | MD: confirm the "new" definition (first-ever vs. first-in-year). |
| C8 | Sales opportunity detection | MD: define what signal(s) constitute an opportunity — currently completely undefined. |
| D4 | Quotation history per customer | MD: a canonical customer-identity policy (see Priority D note on D1-D3-D5 below) before integrating. |
| D6 | Visit history per customer | Same identity-policy decision as D4. |
| D8 | Customer activity timeline | Same identity-policy decision. |
| E2 (extended) | Biggest changes — beyond the current 4 metrics | MD: which additional metrics matter enough to add to the snapshot schema. |
| F4 | Major sales drop alert | MD: a numeric/percentage drop threshold. |
| F5 | Automation failure alert | MD or ops: what failure pattern should actually trigger an alert. |
| G2 | Per-item recommendation confidence | MD/dev: whether per-item confidence is worth the added complexity, and what it should be based on. |
| I4 | MD-only deeper intelligence voice queries | Depends on Section E features being scoped/built first — not a business rule exactly, but a sequencing dependency. |

None of these require new data collection — they require a decision. Recommend batching the "definition" items (C5, C6, C7, C8) into a single short conversation with MD, since they're all the same category of question (what counts as X).

---

## PRIORITY C — NEEDS NEW DATA
*Cannot honestly be built yet — the underlying data does not exist and must be collected operationally, not just decided.*

| # | Feature | What data is missing |
|---|---|---|
| A1 | Smart reorder recommendations (quantity) | Minimum stock level + reorder-quantity policy per product. |
| A2 | Product-specific minimum stock levels | The minimum-stock field itself — doesn't exist anywhere. |
| A5 | Expected stock requirement | Same as A1/A2 — do not build separately. |
| B3 | Customer payment behaviour trends | Payment-date/payment-received history — only current balances exist today. |
| B4 | Expected collection forecasting | Same as B3. |
| B5 | Customers whose outstanding is increasing (per-client) | A per-client daily outstanding capture — needs a `snapshot_capture.py` extension plus weeks of accumulated history. |
| C2 | Salesperson performance | A populated salesperson/rep field — currently always empty in the source data. |
| E4 | Department performance comparison | No per-desk/department metric exists in any snapshot; also needs a comparability decision (see Priority D note). |
| E6 | Business anomaly detection | **HISTORICAL DATA REQUIRED** — months of accumulated daily snapshots, which cannot be fabricated or shortcut. |

---

## PRIORITY D — DO NOT BUILD
*Would be unreliable, unsafe, duplicate existing functionality, or encourage fabricated intelligence.*

| # | Feature | Why not |
|---|---|---|
| D1, D2, D3, D5 (further extension) | Customer 360 / sales / outstanding / tender history per customer | These already ship today via `/api/client/:name` using **substring-match** customer identity with no canonical ID — confirmed real evidence of colliding name variants (e.g. four distinct "Demo Customer 35" strings, three different Federal-Mogul spellings across sources). Extending this further without first fixing the identity-matching approach would compound an already-live risk. **Recommend this existing feature be reviewed/hardened before any further building on top of it, independent of what else Phase 12 covers.** |
| D7 | Customer risk summary | No risk-scoring rule exists anywhere; would combine an already-risky identity join with an invented weighting scheme. This is exactly the "fabricated customer risk score" the brief explicitly prohibits. |
| I5 | "Do X" voice action commands, as direct execution | Would bypass the Approval Engine entirely for an external/business-affecting action. Only buildable if it strictly creates a `SafeActionType` record and routes through the existing (currently production-unused) Approval Engine — never a direct write from voice. |

Also **not a feature but a standing recommendation**: do not automate any of the 3 legacy email jobs' or any new notification feature's send step beyond Kill-Switch gating without also closing the still-open cross-process duplicate-execution guard (Phase 10 finding #4) — a duplicate process would double-send every notification.

---

## Summary counts

- Priority A: 21 (7 already live, 3 already implemented pending wiring, 11 genuinely new-but-unblocked)
- Priority B: 16
- Priority C: 9
- Priority D: 6 (counting D1/D2/D3/D5 as one grouped risk item, plus D7 and I5)

(52 total candidates investigated; see `PHASE11_FUTURE_FEATURES_AUDIT.md` for the full per-feature reasoning behind every placement.)
