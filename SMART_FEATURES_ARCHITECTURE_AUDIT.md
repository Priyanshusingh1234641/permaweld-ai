# Smart Features Architecture Audit — Master Overview

Read-only research phase, completed per explicit instruction: no implementation code, no backend/frontend/web changes, no dependency installs. Every claim below is sourced from source code read in full this session (or, where noted, from direct SQLite queries and grep confirmations run this session), not from trusting prior completion reports at face value. Companion documents (read those for full detail): `SMART_STOCK_DATA_AUDIT.md`, `OUTSTANDING_INTELLIGENCE_AUDIT.md`, `SMART_QUOTATION_AUDIT.md`, `VOICE_COMMAND_ARCHITECTURE.md`, `AUTOMATION_OPPORTUNITY_MATRIX.md`, `SMART_FEATURES_IMPLEMENTATION_PLAN.md`.

## 1. Smart Stock System — summary

See `SMART_STOCK_DATA_AUDIT.md`. Key findings: Opening/Current stock are both raw Excel-entered values (`utils/stock_loader.py`), not reliably related by a formula; the only trustworthy movement source is the separate Dispatch Log sheet, not the stock sheet's own `dispatched` column (99%+ empty); low-stock detection uses a flat, non-configurable <5-unit cutoff identical for every product; no historical stock-over-time snapshot exists anywhere; "Stock Value" in ₹ terms is inherently STALE (SQLite-only, ~108+ days old as of this audit).

## 2. Real Outstanding Intelligence — summary

See `OUTSTANDING_INTELLIGENCE_AUDIT.md`. The authoritative figure (₹17,534,732.53 via `smart_accounts.calculate_outstanding_analysis()`) is reconfirmed unchanged and used directly (no parallel calculation) by `OutstandingAgent`. `TREND_ANALYSIS` explicitly and permanently returns `DATA_NOT_AVAILABLE` — independently reconfirmed via direct SQLite inspection that no historical snapshot table exists. Four distinct, non-interchangeable "outstanding-shaped" figures now exist in this codebase and must stay visually/textually distinct in any Smart Feature.

## 3. Smart Quotation Automation — summary

See `SMART_QUOTATION_AUDIT.md`. GST (hardcoded 18%, correctly IGST/CGST+SGST split) and total calculation are real and must not be altered. Discount calculation **does not exist at all** — it would be new business logic, not automation of something existing. PDF generation is real and already working. Duplicate-quotation protection **does not exist**, but an identical pattern already exists for Sales/Billing/Tender (`dataEntry.routes.ts`'s `check-duplicate/*` endpoints) and should be extended rather than reinvented.

## 4. Daily Business Intelligence

Audited whether the existing Agent Core + existing APIs can already provide each requested element:

| Element | Status | Source |
|---|---|---|
| Daily sales summary | **REAL** | `SalesIntelligenceAgent._sales_summary()` — live Excel via `utils/sales_loader.py`, 3,309+ real transactions |
| Outstanding summary | **REAL** | `OutstandingAgent` on the authoritative source |
| Stock summary (current) | **REAL** (current snapshot only) | `InventoryAgent` SUMMARY mode |
| Low stock alerts | **REAL data, HEURISTIC threshold** | flat <5-unit cutoff, see `SMART_STOCK_DATA_AUDIT.md` §6 |
| Business risks | **REAL, deterministic** | `BusinessMonitoringAgent`'s 7 signals, fixed thresholds in `monitoring_thresholds.py` — never an LLM classification |
| Important changes since yesterday | **DATA NOT AVAILABLE** (for stock & outstanding) | No historical snapshot exists for either domain (confirmed twice, independently, in §1/§2 above) — a real day-over-day figure is only currently possible for **sales**, whose Excel register carries real dates |
| AI-generated explanation | **EXISTING** | Daily Intelligence's Daily Briefing (`agents/orchestrator.py`) already wraps a real LLM call over real signals — reusable as-is, must stay labeled as interpretation, not fact |

**Conclusion:** roughly 80% of "Daily Business Intelligence" is already buildable today purely by composing existing, already-correct agents through the existing `MultiAgentOrchestrator`/dispatcher. The one genuine gap — "changes since yesterday" for stock and outstanding — requires the same new daily-snapshot infrastructure identified independently in the Outstanding audit (§5 there); it is one shared infrastructure gap, not two separate ones, and should be built once and reused by both domains.

## 5 & 6. Voice Command System & Personalized Voice Welcome — summary

See `VOICE_COMMAND_ARCHITECTURE.md`. No voice code exists anywhere in this repository today. Backend changes are **not necessary** for the 6 named commands — all map onto existing pages/endpoints; the work is a client-side intent matcher plus the existing role gates re-checked before navigating. Speech recognition (Chrome/Edge only, not Firefox) and speech synthesis (broad support, voice list is OS-dependent) are both native browser APIs, not something this codebase needs to implement. The greeting's name must come from the authenticated user's real `name` field — never hardcoded — and must default to an opt-in, off-by-default preference.

## 7. Automation Opportunities — summary

See `AUTOMATION_OPPORTUNITY_MATRIX.md`. The existing kill switch → event router → reliable dispatcher → approval engine → safe-action executor chain is real, already built (Phases 5–7), and genuinely enforces "detection can be automatic, but any action requires an `md` approval, and payments/Tally writes/invoice or balance changes/purchases/external messages are structurally forbidden, not merely undone." The one important gap found: the pre-existing Express `scheduler.ts` (3 cron jobs: `dailyAlertCheck`, `eveningSummary`, `autoStockReport`) runs entirely outside this safety chain — this is a decision point for the user, not something to silently migrate or silently ignore.

## Cross-cutting rules reconfirmed for all Smart Features work

- Every AI/intelligence result must show REAL / ESTIMATED / HEURISTIC / STALE / DATA NOT AVAILABLE where applicable — this audit found several places (low-stock threshold, reorder recommendations, excess-stock heuristic, "changes since yesterday") that are currently undisclosed heuristics or genuinely unavailable data, and any UI surfacing them must label them honestly.
- The authoritative outstanding figure and the Data Authority Rule are unchanged and were independently re-verified, not merely re-asserted.
- No forbidden action type may ever become executable — this is enforced structurally by `action_types.py`/`safe_action_registry.py`, not by convention.
- STOP condition honored: no implementation, no backend/frontend edits, no dependency installs were performed to produce this audit.
