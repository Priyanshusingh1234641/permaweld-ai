# Phase 12 — Feature Matrix

One row per feature investigated this phase, per the Phase 11 roadmap. "Already Existing?" marks features that turned out to be built before Phase 12 touched them (a fix or a wiring change, not new business logic).

| Feature | Status | Already Existing? | New Code? | Data Source | Data Authority | Role Access | Automation | Business Rule Needed? |
|---|---|---|---|---|---|---|---|---|
| Customer matching (substring → exact) | **Fixed** | Partially — the endpoint existed, the bug was in its matching logic | Yes — `_exact_match()` helper, 4 call sites changed | Sales register / billing / tender / outstanding (existing loaders) | Mixed (per source), unchanged | md only (unchanged) | None | No — correctness fix, not a new rule |
| Cross-source name-convention matching (sales legal name ↔ tender/billing short name) | **Not built** | No | No | Same as above | N/A | N/A | None | **CANONICAL CUSTOMER ID REQUIRED** — not invented |
| Stock reorder candidates (STRONG/WEAK) wired to live UI | **Wired** | Yes — `InventoryAgent._reorder_recommendations()` (Phase 3) | No new calculation; added to modes list + new UI card | Real current stock + real Dispatch Log | Stock (InventoryAgent) | md, desk4 | None (read-only) | No |
| Standalone Recommendation Feed | **Built** | Partially — `build_daily_briefing()` composer existed; the per-item feed shape did not | New `build_recommendation_feed()` (reuses existing findings/recommendations only) + new `/recommendations` page | Sales/Outstanding/Stock/Risk agent results (existing) | Mixed (per item source) | Per-item (mixed reuse of existing role checks) | None (read-only) | No |
| Dispatch Consumption Trends | **Built** | No | New `dispatch_trends.py` module + new UI tab | Real Dispatch Log (`utils/stock_loader.get_dispatch_df()`) | Stock | md, desk4 | None (read-only) | No — thresholds are disclosed analytical constants, not fabricated data |
| Product Sales Trends (year-over-year) | **Built** | Partially — `_top_products`/`_growth_analysis` existed; per-product trend did not | New `PRODUCT_TRENDS` capability + `_product_trends()` on `SalesIntelligenceAgent` + new page | Real sales register (`utils/sales_loader.py`) | Sales register | md, desk1 | None (read-only) | No — still-accumulating-year exclusion is an objective completeness check, not invented |
| Top-Selling Products (surfaced in next-app) | **Wired** | Yes — `SalesIntelligenceAgent._top_products()` (Phase 4) | No new calculation; new UI card only | Real sales register | Sales register | md, desk1 | None | No |
| Top 5 Business Risks | **Extended** | Yes — Command Center's "Top Priority Issues" (Phase 8), was capped at 3 | One-line slice change (3→5); no new logic | Existing unified alert union (outstanding/stock/sales/quotation/automation) | Mixed (per alert source) | md (Command Center gate) | None | No |
| Critical Business Alerts (Outstanding/Stock/Data Quality/Sales) | **Already satisfied** | Yes — fully, via existing `buildUnifiedAlerts()` | None | OutstandingAgent / InventoryAgent / SalesIntelligenceAgent / existing discrepancy checks | Correctly separated per category, verified this phase | Per-category existing gates | None | No |
| MD Daily Briefing — manual send | **Built** | Partially — the briefing content existed; sending it did not | New `format_daily_briefing_email()`, new `send-daily-briefing` endpoint (Express + FastAPI), new manual-trigger UI button | Same real `build_daily_briefing()` content | Mixed (per section source) | md only | **Manual trigger only** — Kill-Switch gated, never scheduled | Small — recipient is always explicitly typed by the MD, never a default |
| Voice: fast-moving products query | **Built** | No (as a voice query) — reuses existing `movement_classification` per product | New intent + response builder | Existing `/stock-intelligence` response | Stock | STOCK_ROLES | None | No |
| Voice: no-recent-movement query | **Built** | No (as a voice query) | New intent + response builder | Existing `/stock-intelligence` response | Stock | STOCK_ROLES | None | No |
| Voice: "who should I follow up with today" | **Built** | No | New intent + response builder | Existing `/outstanding` response (`customers[]`, already sorted by collection priority) | OutstandingAgent | ACCOUNTS_ROLES | None | No |
| Voice: "why is this customer a priority" (follow-up) | **Built** | No | New intent + context-ref mechanism (Voice Follow-Up Rule) | Same fetch as the query above — never re-fetched, never fabricated | OutstandingAgent | ACCOUNTS_ROLES | None | No |
| Voice: "today's biggest risks" phrasing | **Extended** | Yes — routes to the existing `critical_issues` intent | New trigger phrases only | Existing alert union | Mixed | Existing (role: []) | None | No |

## Summary counts

- Fixed (real bug closed): 1
- Wired (existing logic, new UI surface): 3
- Extended (existing feature, small addition): 2
- Built (genuinely new, but strictly bounded to existing data/rules): 7
- Already satisfied (verified, no new code needed): 1
- Not built — business/data gap documented, not guessed: 2 (canonical customer ID; and by extension every feature this phase deliberately left alone per `PHASE12_CUSTOMER_MATCHING_REVIEW.md`)
