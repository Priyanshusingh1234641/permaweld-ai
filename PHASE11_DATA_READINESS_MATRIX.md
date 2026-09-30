# Phase 11 — Data Readiness Matrix

Companion to `PHASE11_FUTURE_FEATURES_AUDIT.md` (full reasoning/evidence per feature). One row per candidate feature investigated. "Already Live" status means the feature is not future work — it ships today.

Legend — **Real Data Available?**: REAL / STALE / HEURISTIC / DATA NOT AVAILABLE. **Data Authority**: which pipeline is authoritative for this feature's figures (or N/A). **Business Rule Available?**: YES / NO — BUSINESS RULE REQUIRED / N/A. **Automation Risk**: NONE / LOW (read-only) / MEDIUM (external send, Kill-Switch class) / HIGH (would touch a forbidden action type).

| Feature | Business Value | Real Data Available? | Data Authority | Business Rule Available? | Role Access | Automation Risk | Status |
|---|---|---|---|---|---|---|---|
| **A1** Smart reorder recommendations (qty) | High | DATA NOT AVAILABLE (min-stock/reorder-qty) | Stock (n/a — no authoritative qty exists) | NO — BUSINESS RULE REQUIRED | md, desk4 | LOW if built read-only | Priority C |
| **A2** Product minimum stock levels | High | DATA NOT AVAILABLE | N/A | NO — master data needed | md, desk4 | NONE (config) | Priority C |
| **A3** Stock shortage prediction (date) | Medium | STALE (dispatch data 2.5mo old) | Stock (existing loader) | N/A | md, desk4 | LOW | Priority B |
| **A4** Dispatch consumption trends | Medium | REAL (but STALE window) | Stock (existing loader) | N/A — pure arithmetic | md, desk4 | NONE | **Priority A** |
| **A5** Expected stock requirement | Medium | DATA NOT AVAILABLE | N/A | NO — duplicate of A1/A2 | md, desk4 | NONE | Priority C |
| **A6** Purchase/reorder suggestions (list) | High | REAL — already computed | Stock (InventoryAgent) | N/A — rule already approved | md, desk4 | NONE (read-only) | **Priority A — already built, needs wiring** |
| **A7** Fast-moving product intelligence | — | REAL | Stock intelligence | N/A | md, desk4 | NONE | **ALREADY LIVE** |
| **A8** No recent movement alerts | — | REAL (with disclosed staleness caveat) | Stock intelligence | N/A | md, desk4 | NONE | **ALREADY LIVE** |
| **B1** Daily collection progress | High | REAL (aggregate); operationally DATA NOT AVAILABLE (no snapshot history yet) | OutstandingAgent | N/A | md, desk3 | NONE | Priority A (operational wait) |
| **B2** Collection target vs actual | High | DATA NOT AVAILABLE — target | OutstandingAgent | NO — BUSINESS TARGET REQUIRED | md, desk3 | NONE | Priority B |
| **B3** Customer payment behaviour trends | High | DATA NOT AVAILABLE (no payment-date field) | OutstandingAgent | N/A — data gap, not rule gap | md, desk3 | NONE | Priority C |
| **B4** Expected collection forecasting | High | DATA NOT AVAILABLE | OutstandingAgent | N/A — data gap | md, desk3 | NONE | Priority C |
| **B5** Customers with increasing outstanding | Medium | DATA NOT AVAILABLE at per-client level | OutstandingAgent | N/A — needs new capture + history | md, desk3 | NONE | Priority C |
| **B6** Follow-up priority recommendations | High | REAL — already computed | OutstandingAgent | N/A — rule already approved | md, desk3 | NONE | **ALREADY LIVE (surfacing only)** |
| **B7** Collection ageing intelligence | High | REAL — already computed, reconciled | OutstandingAgent | N/A | md, desk3 | NONE | **ALREADY LIVE (surfacing only)** |
| **B8** MD daily collection briefing | High | REAL (parts) / DATA NOT AVAILABLE (trend part) | OutstandingAgent | N/A | md | LOW–MEDIUM if sent | Priority A (composite) |
| **C1** Monthly sales target vs actual | High | DATA NOT AVAILABLE — target | Sales register | NO — BUSINESS TARGET REQUIRED | md, desk1 | NONE | Priority B |
| **C2** Salesperson performance | Medium | DATA NOT AVAILABLE (field unpopulated) | Sales register | N/A — data gap | md, desk1 | NONE | Priority C |
| **C3** Customer growth/decline | High | REAL | Sales register (SalesIntelligenceAgent) | NO — threshold rule needed | md, desk1 | NONE | Priority B |
| **C4** Product sales trends | Medium | REAL | Sales register | N/A | md, desk1 | NONE | **Priority A** |
| **C5** Lost customer detection | High | REAL | Sales register | NO — window definition needed | md, desk1 | NONE | Priority B |
| **C6** Repeat customer analysis | Medium | REAL | Sales register | NO — minor definition needed | md, desk1 | NONE | Priority B |
| **C7** New customer analysis | Medium | REAL | Sales register | NO — minor definition needed | md, desk1 | NONE | Priority B |
| **C8** Sales opportunity detection | High | DATA NOT AVAILABLE — no definition exists | Sales register | NO — BUSINESS RULE REQUIRED | md, desk1 | NONE | Priority B |
| **D1** Customer 360 profile | High | HEURISTIC (substring-match join) | Mixed (sales/outstanding/tender) | NO — canonical-ID policy needed | md (current) | NONE | **ALREADY LIVE — flagged risk** |
| **D2** Sales history per customer | Medium | HEURISTIC (same join) | Sales register | NO | md | NONE | ALREADY LIVE — flagged risk |
| **D3** Outstanding history per customer | Medium | HEURISTIC (same join) | OutstandingAgent (not reconciled at this level) | NO | md | NONE | ALREADY LIVE — flagged risk |
| **D4** Quotation history per customer | Medium | REAL data, not integrated | Quotation log | NO — identity rule needed | md | NONE | Priority B |
| **D5** Tender history per customer | Medium | HEURISTIC (same join, worst fragmentation observed) | Tender data | NO | md | NONE | ALREADY LIVE — flagged risk |
| **D6** Visit history per customer | Low–Medium | REAL data, not integrated | Visit tracker | NO — identity rule needed | md | NONE | Priority B |
| **D7** Customer risk summary | High | DATA NOT AVAILABLE — no scoring rule | Mixed | NO — BUSINESS RULE REQUIRED | md | NONE | **Priority D — do not build** |
| **D8** Customer activity timeline | Medium | Mixed REAL, unintegrated | Mixed | NO — identity rule needed | md | NONE | Priority B |
| **E1** Top 5 business risks today | High | REAL | Mixed (existing alert union) | N/A — trivial extension | md | NONE | **Priority A** |
| **E2** Biggest changes since yesterday | High | REAL calc; DATA NOT AVAILABLE operationally (0 snapshots) | Snapshot store | N/A (current 4 metrics) | md | NONE | Priority A (operational wait) |
| **E3** Areas requiring management attention | — | REAL | Mixed | N/A | md | NONE | **ALREADY LIVE** |
| **E4** Department performance comparison | Medium | DATA NOT AVAILABLE | N/A | NO — BUSINESS RULE REQUIRED | md | NONE | Priority C |
| **E5** Data quality warnings | — | REAL | Mixed | N/A | md | NONE | **ALREADY LIVE** |
| **E6** Business anomaly detection | High | DATA NOT AVAILABLE — HISTORICAL DATA REQUIRED | Snapshot store | N/A | md | NONE | Priority C |
| **F1** Daily MD briefing (sent) | High | REAL (content) | Mixed | NO — small delivery-param rule | md | MEDIUM (external send, Kill-Switch class) | Priority A (content ready) |
| **F2** Critical outstanding alert | High | REAL | OutstandingAgent | N/A | md, desk3 | MEDIUM | **Priority A** |
| **F3** Critical stock alert | High | REAL | Stock intelligence | N/A | md, desk4 | MEDIUM | **Priority A** |
| **F4** Major sales drop alert | High | DATA NOT AVAILABLE (needs snapshot history) | Snapshot store | NO — threshold rule needed | md | MEDIUM | Priority B |
| **F5** Automation failure alert | Medium | REAL | Scheduler status | NO — small threshold rule | md | MEDIUM | Priority B |
| **F6** Data quality alert | Medium | REAL | Mixed | N/A | md | MEDIUM | **Priority A** |
| **G1** Standalone recommendation feed | High | REAL | Mixed (4 agents) | N/A | mixed (per-finding) | NONE | **Priority A** |
| **G2** Per-item confidence labeling | Medium | Section-level REAL; per-item DATA NOT AVAILABLE | Mixed | NO — needed for per-item only | mixed | NONE | Priority A (section) / B (per-item) |
| **I1** Specific stock/outstanding voice queries | Medium | REAL (stock) / HEURISTIC (outstanding, per D) | Stock / OutstandingAgent | N/A (stock) | per existing role map | NONE | Priority A (stock) / B (outstanding) |
| **I2** Follow-up/context-aware voice commands | Medium | N/A — frontend state only | N/A | N/A | per existing role map | NONE | **Priority A** |
| **I3** Role-aware attention voice queries | — | REAL | Mixed | N/A | per existing role map | NONE | **ALREADY LIVE** |
| **I4** MD-only deeper intelligence voice queries | Medium | Depends on Section E | Mixed | N/A | md | NONE | Priority B (dependency) |
| **I5** "Do X" voice action commands | High risk if built wrong | N/A | N/A | NO — must route through Approval Engine | md/relevant desk | HIGH if built as direct execution | **Priority D as direct execution** |

## Cross-cutting infrastructure rows (not features, but load-bearing context)

| Item | Status |
|---|---|
| OutstandingAgent pipeline | REAL, authoritative, confirmed still the sole outstanding source (₹17,534,732.53-class figure). Never use the SQLite figure in `data/permaweld.db`. |
| Daily Snapshot store | Code REAL and correct; **zero records currently on disk** — purely operational/time gap. |
| Approval Engine | REAL, tested, full CRUD + UI — but **zero real production `.create()` callers today** (only a manual MD test endpoint). |
| Safe Action Framework | REAL, tested — same "built but production-unused" status as Approval Engine. |
| Kill Switch | REAL, persisted, and (Phase 10.1) now checked by all 3 legacy scheduled jobs. |
| Gmail / WhatsApp send infra | REAL, configured, working credentials confirmed in `.env`. |
| Cross-process duplicate-execution guard (all 5 cron jobs) | Still missing (Phase 10 finding #4, unfixed) — relevant risk for any new scheduled feature. |
| `stock_data.xlsx` freshness | STALE — last modified 2026-06-29, ~2 months old as of 2026-09-05. Operational data-entry gap. |
| Customer identity matching | HEURISTIC (substring match) everywhere it's used today — no canonical ID exists. |
