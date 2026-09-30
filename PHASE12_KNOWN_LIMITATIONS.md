# Phase 12 — Known Limitations

## 1. Canonical customer ID still does not exist

The customer-matching fix (Part 1) closes a real over-merge bug but does not — and cannot — make cross-source customer lookups (sales register name ↔ tender/billing/outstanding name) reliably find each other when the two sources use different naming conventions for the same real company. This requires a canonical customer ID or an MD-approved mapping table, neither of which is invented here. See `PHASE12_CUSTOMER_MATCHING_REVIEW.md`.

## 2. Dispatch Consumption Trends are scoped to a fixed, aging historical window

`data/stock/stock_data.xlsx`'s Dispatch Log has not been updated since 2026-06-26 (confirmed again this phase — still 115 rows, same date range as Phase 11 found). Every dispatch-derived trend is honestly scoped to this window (`coverage_note` discloses it explicitly), but it will not reflect any real activity since that date until dispatch entry resumes. This is an operational data-entry gap, not a code defect.

## 3. Product Sales Trends exclude the current fiscal year by design

The still-accumulating-year exclusion (`PRODUCT_TREND_MIN_YEAR_COMPLETENESS_RATIO`) means the trend view always lags one year behind "now" — it compares the two most recent *complete* years, not the current one. This is a deliberate, disclosed tradeoff to avoid the severe false-decline artifact found during this phase's own testing (109/126 products falsely flagged "DECREASING" before the fix). The tradeoff: a genuinely important trend that started this fiscal year won't show up until next year's data is substantial enough to compare.

## 4. The Approval Engine remains unused by any Phase 12 feature

Consistent with the Phase 11 finding that the Approval Engine has zero real production callers, Phase 12 deliberately did not route the new MD Daily Briefing send (or anything else) through it — introducing its first real caller alongside several other new features was judged an unnecessary compounding of integration risk. The MD Daily Briefing send instead uses the same Kill-Switch-only pattern Phase 10.1 already established for the 3 legacy scheduled jobs, plus a mandatory manual trigger with an explicitly-typed recipient. This remains a real, open architectural gap — not a Phase 12 regression, but not closed either.

## 5. `server/` (Express layer) still has no automated test runner

Confirmed unchanged from Phase 10.1: no `jest`/`vitest`/`supertest`, no test script in `server/package.json`. Every new Express route added this phase (`/stock-intelligence/dispatch-trends`, `/notifications/send-daily-briefing`) was verified via live HTTP calls with real JWTs (see `PHASE12_IMPLEMENTATION_REPORT.md`'s live verification section) rather than an automated regression suite, consistent with how this layer has always been verified in this project.

## 6. The Recommendation Feed's per-item "why" is section-level, not deeply granular

Each feed item's `why` text traces to real data (a specific customer's risk classification, a specific product's stock status, or an agent's own findings list), but for the "agent-level" recommendation items (as opposed to the per-customer/per-product ones), the `why` is the agent's *entire* high-severity findings list, not a single specifically-linked finding — because the underlying agents' `recommendations` arrays were never built with a 1:1 finding-to-recommendation mapping. This is disclosed honestly (the `why` text lists real findings, never a fabricated link) but is coarser than the per-customer/per-product items.

## 7. Voice follow-up context is per-session, not persisted

The "why is this customer a priority" follow-up only works if "who should I follow up with today" was the immediately preceding voice command in the same browser session (held in a React ref, not persisted to storage or the server). Asking "why" without that context, or after a page reload, honestly responds that no prior customer is in context — it never guesses or reuses stale state from a different session.

## 8. Fast-moving / no-recent-movement voice queries inherit the same staleness as the underlying data

Since both reuse the existing `/stock-intelligence` response's `movement_classification` field, they inherit the same Dispatch Log staleness described in Limitation 2. A voice answer of "3 products are fast-moving" is only as current as the last dispatch entry, not "as of today."

## 9. No cross-process duplicate-execution guard (Phase 10 finding #4, still open)

Unrelated to Phase 12's own changes, but relevant context for the new `/notifications/send-daily-briefing` endpoint: if two Express processes ran simultaneously, a rapid double-click (or a race in some future automated caller) could theoretically fire two sends. The manual, explicit-recipient design mitigates this heavily in practice (a human has to click twice), but the underlying infrastructure gap remains unfixed and out of this phase's scope.
