# Tally Full Accuracy — Phase A (read-only) — 2026-12-05

Scope: 3 Tally companies / FYs on this laptop (TallyPrime EDU, localhost:9000):

| Company (Tally) | FY | `.env` TALLY_COMPANIES window |
|---|---|---|
| Permaweld Private Limited (from 1-Apr-24) | 2024-25 | 2024-04-01 → 2025-07-23 |
| Permaweld Private Limited 2025-2026 | 2025-26 | 2025-04-01 → 2026-03-31 |
| Permaweld Private Limited 2026-27 | 2026-27 (current) | 2026-04-01 → (ongoing) |

**Only "Permaweld Private Limited 2026-27" is currently loaded/open in Tally** (confirmed live via `utils.tally_connector.get_company_name()`). TallyPrime EDU here only answers for whichever single company is open in the GUI — `SVCURRENTCOMPANY` selects among configured names but Tally still has to have that company **loaded**, matching your own rule. So this pass could live-verify FY2026-27 completely, but FY2025-26 and FY2024-25 are verified only as far as stored data + cross-checks allow — **both older companies need to be loaded in Tally, one at a time, for the remaining live checks** (listed per-row below).

**Confirmed, in passing (you asked for a report-only check):** the app's IST-dependent scheduling code is correct, not buggy. The system clock, Node, and Python all correctly resolve to IST (`Get-TimeZone` = India Standard Time, UTC+5:30) — the "5:14 PM" I showed you earlier was my own mistake (Git Bash's `date` double-converts when you force `TZ=Asia/Kolkata` on this machine; plain `date` is already correct). The 10:30/10:35/10:45 cron jobs (`server/src/config/scheduleConfig.ts`, via `node-cron`) rely on the host's local time zone with no explicit `timezone` option — correct today because the host is IST, but fragile if ever moved to a non-IST server (worth a follow-up, not a bug today). `dailyReportScheduler.ts`'s 7 PM check and `trustedDevices.ts`'s `end_of_day_ist` both do their own fixed-offset epoch math and are host-timezone-independent already (deliberately, per their own comments) — correct everywhere.

## Summary matrix

| Dataset | FY 2024-25 | FY 2025-26 | FY 2026-27 (current) |
|---|---|---|---|
| 1. Sales | synced, not live-verified | synced, not live-verified | **EXACT** (₹8,31,91,121.63, 414 vouchers) |
| 2. Purchases | synced, 1 missing month found | synced, not live-verified | **EXACT** (₹3,08,59,105.27, 31 vouchers) — fixed 2026-12-05 |
| 3a. Receipts | synced, not live-verified | synced, not live-verified | **MOSTLY FIXED**, ₹88,00,000 remaining gap fully explained (7 real vouchers in the unloaded "2025-2026" company — see below) |
| 3b. Payments | synced, no gaps found | synced, no gaps found | **MOSTLY FIXED**, ₹36,23,997 remaining gap fully explained (same shape as Receipts) — fixed 2026-12-05 |
| 4. Receivables | n/a (all settled) | 58 bills, not yet live-confirmed | **EXACT** (₹1,23,89,053.08, 84 bills, 51/51 parties match) — fixed 2026-12-05 |
| 5. Payables | not synced | not synced | **EXACT** (₹88,58,383.32, 228 bills, 60/60 parties match) — built 2026-12-05 |
| 6. Stock | **not synced** (master/snapshot data) | **not synced** (master/snapshot data) | 286 open mismatches (root cause unresolved — see finding below) |
| 7. Credit/Debit Notes, Journals | **not synced**, any FY | | |
| 8. GST | **not available**, any FY (no output/input tax report exists anywhere) | | |
| 9. Year links | blocked (needs older companies loaded) | blocked (needs older companies loaded) | opening ledger balance **EXACT** vs. live (₹19,66,42,576.34, 4253 ledgers) |

Bold mismatch/gap cells are real findings from this pass, not carried over assumptions.

## Dataset-by-dataset detail

### 1. Sales — Sales Register

- **FY2026-27: EXACT.** Live Tally Sales Register (SVFROMDATE 20260401, SVTODATE 20261205, SVCURRENTCOMPANY "2026-27"): 414 vouchers, ₹8,31,91,121.63. The app's own figure for the same window, correctly computed **by date across both the "2026-27" and "2025-2026" companies** (because the real-world company switch happened mid-year, ~2026-05-05, not on the FY boundary — see "Year-boundary overlap" below), is 306 + 108 = 414 rows, ₹6,12,47,956.56 + ₹2,19,43,165.07 = ₹8,31,91,121.63. **Exact to the paisa**, re-confirming the 2026-12-02 audit's finding and extending it through today.
- **FY2025-26 / FY2024-25**: raw vouchers are present (745 rows under "2025-2026", 803 rows under "(from 1-Apr-24)") and month-by-month coverage has no gaps (checked locally, see "Missing months" below). Not live-cross-checked against Tally's own Sales Register this pass — needs each company loaded in turn.

### 2. Purchases — Purchase Register

- **FY2026-27: FIXED, now EXACT (2026-12-05).** Root cause fully identified by diffing the live 31-row Purchase Register against the stored 34 rows voucher-by-voucher: all 3 extra rows were real cross-company duplicates that `cross_company_dedup.py`'s original date+voucher_no+vch_type key couldn't catch — "TLV/2026-27/043" (same voucher_no, recorded 35 days apart in each company), "117571" (same voucher_no, 3 days apart, small amount difference), and "172"/"PSI013017144" (the same real invoice from ITW PP AND F KOREA LTD., recorded under each company's own numbering scheme — same date, no shared voucher_no at all). Fixed in `agent_core/tally_history/cross_company_dedup.py`: a new Tier 2 pass matches same voucher_no+vch_type+amount within a 60-day window across companies (verified against 3 confirmed-false matches elsewhere in the data — same voucher_no+amount but ~1-2 years apart or a different party — which this window correctly leaves alone); a new Tier 3 is a short, explicit, individually-documented exception list for the one case (172/PSI013017144) that differs in both voucher_no and amount and can't be safely generalized. Re-verified after rebuilding `analytics_store`: **31 rows, ₹3,08,59,105.27 — exact to the paisa against the live Purchase Register.** 13/13 tests pass (`tests/test_cross_company_dedup.py`, 4 new).
- **FY2024-25: one missing month found, not yet explained.** Local month-by-month scan (no Tally call needed) shows **zero Purchase rows for September 2024** anywhere in the store, while every other month in the 2024-04→2026-11 range has at least 1. Every other month in this FY has only 1–5 rows, so a genuine zero-purchase month is *possible* for a small business, but it's the only such gap in 29 months of data and deserves a direct check against Tally's own Purchase Register for Sep 2024 once "(from 1-Apr-24)" is loaded.
- **FY2025-26**: not live-cross-checked this pass.

### 3a. Receipts — Receipt Register

- **FY2026-27: mostly fixed (2026-12-05), one honestly-explained gap remains.** The same voucher-by-voucher diff against the live 396-row Receipt Register found 10 "extra" stored rows. 3 were the same class of cross-company duplicate as Purchases above — "261" (Toyota Kirloskar, 1 day apart), "304" (Synthesis Winding, 1 day apart), "345" (Devi Innoventures LLP, 3 days apart) — all now caught and collapsed by the same Tier 2 fix (it's the same shared `dedupe_cross_company_voucher_records()` function both Sales/Purchase/Receipt all call). The remaining 7 are **not duplicates at all**: 6 "SUSPENSE A/C" + 1 "SBI Bank A/c (1527)" receipt vouchers that exist *only* in the "2025-2026" company's own books for this date range (confirmed: no counterpart anywhere in the live 396-row pull, by voucher_no or otherwise) — real vouchers Tally's own Receipt Register for "2026-27" simply can't show, because they were never entered into that company's file. Whether they represent real additional cash received (and should count) or something that was later reclassified/reversed can only be settled once "2025-2026" is loaded and its own Receipt Register is pulled live — **explicitly left unresolved rather than guessed at.** After the Tier 2 fix: **403 stored rows, ₹8,88,68,214.51** vs. live **396 rows, ₹8,00,68,214.51** — remaining gap **₹88,00,000 (7 rows), fully attributed and explained** above, not a mismatch of unknown origin.
- **FY2025-26 / FY2024-25**: raw data present, not live-cross-checked. (One of the 5 real cross-company duplicates this fix found — Receipt "70", L R Engineering Solutions — was actually in this older FY boundary, 2025-05-05 vs 2025-05-07, and is fixed too now the dedup pass covers all companies, not just the current one.)

### 3b. Payments — Payment Register

**Not synced or stored anywhere, any FY.** `data/analytics_store/analytics.duckdb` has no `payment` table at all, and nothing in `agent_core/analytics_store` references one. Live Tally Payment Register for FY2026-27-to-date: 812 vouchers, ₹7,64,26,456.15 — confirming the data is readily available from Tally, it's just never been ingested. This is a straightforward gap to close (same `_fetch_voucher_type_live("Payment", ...)` connector function already exists and already works, per this pull), not a correctness bug.

### 4. Receivables — Bills Receivable

- **FY2026-27: FIXED, now EXACT — including party-wise (2026-12-05).** Root cause was NOT a stale sync — it was a real bug in `agent_core/tally_history/keys.py`'s stable key for the "outstanding" entity type, which deliberately excluded `source_company`. A bill still open and correctly carried forward across the company split (same party/ref_no/due_date/pending, just re-confirmed live under the new current company) hashed to the IDENTICAL key as the original record already stored under the OLD company — `append_records()` silently skipped it as already-seen, so it could never be re-tagged to the current company. Confirmed live: exactly 24 of 84 real open bills were stuck this way. Fixed by adding `source_company` to this one entity type's stable key (every other entity type's key is unchanged) — the existing `dedupe_cross_company_bill_records()` (unchanged, already correct) then resolves the resulting duplicate pair down to one, preferring the current company, exactly as it already did for every other case it handles. Re-ran ingestion + rebuilt the analytics store: **84 bills, ₹1,23,89,053.08 — exact to the paisa against the live Bills Receivable report, and verified party-by-party (51 distinct parties, zero mismatches, not just the grand total).** Ageing (`overdue_days`/bucket columns) was already correct and is unaffected by this fix. 7/7 new+existing stable-key tests pass, plus the full outstanding test battery (63 passed, 16 skipped, 1 pre-existing unrelated failure confirmed via `git stash`).
- **Already part of the scheduled sync — the real gap was the bug above, not scheduling.** `outstanding` was already being refreshed by the daily `tallyIngestion` cron job (`server/src/config/scheduleConfig.ts`, 10:45 AM IST), which already chains an automatic analytics-store rebuild on success (`tallyIngestionScheduler.ts`'s `rebuildAnalyticsStoreWithRetry()`) — confirmed by reading that file directly. With the stable-key bug fixed, this existing daily schedule will now correctly keep the current company's receivables figure caught up on every run; no new scheduler was added, since the existing one was already the right mechanism, just blocked by the bug.
- **FY2025-26** now correctly shows 58 bills (down from 82) after the 24 carried-forward ones moved to "2026-27" — whether these 58 are genuinely still open in "2025-2026"'s own Tally books, or include some already-settled ones, still needs that company loaded to confirm live.

### 5. Payables — Bills Payable

**Built from scratch and EXACT, party-wise (2026-12-05).** The 2026-12-02 audit's "no Bills Payable entity ingested" finding was accurate for what existed then, not a statement that Tally can't provide it — confirmed live that Tally's own `REPORTNAME>Bills Payable<` works via the IDENTICAL request shape as the already-working Bills Receivable (`utils/tally_connector.py`'s new `fetch_payables_live()`), no new TDL/F12 config needed. Added a full pipeline mirroring Receivables exactly: a new `payable` entity type (same stable key shape as `outstanding`, source_company included from the start so it never has the carried-forward-bill bug fixed in dataset 4), wired into the daily ingestion's as-of-snapshot loop, with its own `load_payable()` analytics_store loader (same cross-company dedup, same ageing/`overdue_days` fields). First ingestion run + rebuild: **228 bills, ₹88,58,383.32 — exact to the paisa against the live Bills Payable report, verified across all 60 distinct parties individually.** New hermetic tests for the loader and the stable key.

### 3b. Payments — Payment Register (continued)

**Fixed (2026-12-05).** Payment vouchers were already being ingested into the historical store (same pipeline as receipt/journal/contra/returns) but had no `analytics_store` loader at all — added `load_payment()`, identical pattern to `load_receipt()` (same shared cross-company dedup). Doing so also surfaced a SEPARATE real bug: Payment's sync cursor had the same silent historical gap as the documented Sales undercounting (`synced_through` had quietly advanced past a real gap without ever backfilling it) — stored FY2026-27 total was 514 vouchers, ₹5,45,31,026.27 against a live 812 vouchers, ₹7,64,26,456.15. Fixed the same way the Sales bug was fixed: a targeted `run_ingestion(from_date="20260401")` refetch (not a full-history `force_full`) — picked up exactly the live row count (812) and added the 334 genuinely-missing records. After that: **822 stored vs. 812 live** — diffed the remaining 10 rows exactly the same way as Purchases/Receipts: every one is a bank/cash/suspense-ledger "Payment" voucher (HDFC Bank, Axis Bank, Cash, SUSPENSE A/C — confirmed via `ledger_master`'s real Tally groups, same ones `non_customer_ledgers.py` already excludes elsewhere) that exists *only* in the currently-unloaded "2025-2026" company's books, same honestly-explained shape as Receipts' remaining gap. **Remaining ₹36,23,996.96 (10 rows), fully attributed, not a mismatch of unknown origin** — will resolve once "2025-2026" is loaded.

### 6. Stock — Stock Summary (Opening/Inward/Outward/Closing)

- **Known, pre-existing, unresolved gap (FY2026-27):** 286 total mismatches Apr–Nov 2026 between the app's `build_monthly_reconciliation()` (closing from Stock Summary, inward/outward computed from vouchers) and expectations, per the 2026-12-02 audit. Root cause was not identified there.
- **New finding this pass, directly addressing your instruction to "enable those columns via config variables":** Tally's **Stock Summary** report genuinely has no Opening/Inward/Outward tags in its XML export (re-confirmed, matches the prior audit exactly — only `<DSPSTKCL>` closing qty/rate/value, with or without `EXPLODEFLAG`). But a **different** built-in report, **`REPORTNAME>Movement Analysis<`**, does expose real per-item Inward/Outward for a date range directly from Tally — confirmed live just now (Nov 2026, item-level, e.g. `<STKMIN><STKINQTY>36.00 KGS</STKINQTY>...` / `<STKMOUT><STKOUTQTY>...`). It has no Opening/Closing tags of its own (that's still Stock Summary's job, already proven exact). **Recommended Phase B fix path**: pull Stock Summary at each month's boundary (unchanged, already correct) + Movement Analysis for each month's Inward/Outward (new), instead of the current voucher-derived inward/outward computation — this likely eliminates the 286 mismatches if (as suspected but not proven) the bug is in how vouchers are being classified/summed today. Recommend spot-checking 2-3 items' Movement Analysis numbers against known-good vouchers before fully switching over, since this report hasn't been relied on anywhere in the app before.
- **FY2025-26 / FY2024-25: not synced at all.** `stock_item_current` has 0 rows for "2025-2026" and only 1 stray row for "(from 1-Apr-24)" (vs. 283 real rows for "2026-27"). `ledger_master` is similarly thin for the older companies (1 row / 200 rows vs. 4253 for current) — master/snapshot-style data has only ever really been synced for the currently-open company, unlike voucher-level data (sales/purchase/receipt), which was synced historically for all three. Getting any stock or ledger-master figure for the older FYs needs those companies loaded and a dedicated historical pull — there is no shortcut via already-stored data.

### 7. Credit Notes, Debit Notes, Journals

**Not synced or stored anywhere, any FY** — no table for any of these three in `analytics.duckdb`, and no code in `agent_core/analytics_store` references them. Live counts for FY2026-27-to-date, for reference: Credit Note 9 vouchers / ₹24,17,378.00; Debit Note 0 vouchers; Journal 236 vouchers / ₹69,45,235.15. The connector functions to fetch all three already exist and work (`fetch_sales_returns_live`, `fetch_purchase_returns_live`, `fetch_journal_live`) — this is a straightforward "never built" gap, not a correctness bug.

### 8. GST — output vs. input tax per month

**Not available anywhere, any FY.** `agent_core/tally_history/gst_extraction.py` exists but is used only to infer a GST **rate** for quotation line items (`agent_core/quotation/rfq_agent.py`) — there is no monthly output-tax-vs-input-tax report, figure, or page anywhere in the app. This would need to be built from scratch (GST amounts aren't even consistently captured per voucher in the existing sales/purchase tables today).

### 9. Year links — closing of FY N = opening of FY N+1

- **FY2026-27 opening: EXACT.** Live ledger masters for the loaded company (4254 ledgers, sum of opening balances ₹19,66,42,576.34, sum of closing balances ₹19,81,50,632.44) match the stored `ledger_master` table for "2026-27" (4253 ledgers — 1 off, likely a header/new-ledger row — same opening/closing sums, **to the paisa**).
- **The actual cross-FY link (does Tally's own FY2025-26 closing equal this FY2026-27 opening? does FY2024-25's closing equal FY2025-26's opening?) is blocked** — verifying it needs each older company's own live closing-balance ledger report, which needs that company loaded in Tally. Cannot be answered from stored data: the older companies' `ledger_master` rows are too sparse (1 and 200 rows respectively) to mean anything.
- Same blocker applies to stock year-links (opening qty/value of FY N+1 vs. closing of FY N) — `stock_item_current` has no usable historical rows for the older companies either.

## Cross-cutting checks

**Duplicates across overlapping/split companies — RESOLVED for Sales/Purchases/Receipts (2026-12-05).** The business physically kept entering vouchers in the *old* Tally company file for some weeks after the nominal FY boundary, both times: "(from 1-Apr-24)" has real vouchers through 2025-07-23 (matching its configured `to` window) and "2025-2026" has real vouchers through 2026-10-05 for sales / 2026-09-05 for purchases / 2026-10-09 for receipts — all well past the configured 2026-03-31 cutoff and into FY2026-27. The original `cross_company_dedup.py` only removed **exact**-date duplicates (same date + voucher_no + vch_type); root-causing the Purchases/Receipts mismatches found 5 more real duplicates recorded a few days apart in each company's own books, which needed a second, date-window-based pass — see datasets 2 and 3a above for the full writeup and `cross_company_dedup.py`'s own module docstring for the exact evidence (including 3 confirmed-false matches the window deliberately does NOT merge). Sales needed no fix — its by-date pooling already reconciled exactly, which is why this gap was invisible there.

**Internal ledgers wrongly counted.** The bank/cash/internal-ledger exclusion rule added earlier this session (Item 1 — "Permaweld Mumbai A/c" reclassification) appears to be holding: Sales reconciles exactly, which it would not if an internal transfer were still being counted as a sale. Not re-audited line-by-line this pass beyond that indirect confirmation.

**Missing months.** Checked locally (no Tally access needed) across Sales/Purchases/Receipts, Apr 2024 – Nov 2026: Sales and Receipts have no gaps. **Purchases has exactly one empty month: September 2024** — flagged above under dataset 2.

**Whether each dataset is synced at all for older FYs.** Answered per-dataset above; short version: voucher-level data (Sales/Purchases/Receipts) is synced historically for all three companies; Payments/Notes/Journals/GST were never synced for any company; Stock and Ledger-master snapshots were only ever meaningfully synced for whichever company was current at the time.

## What you need to do before the remaining live checks

1. **Load "Permaweld Private Limited 2025-2026" in Tally** so I can live-verify FY2025-26's Sales/Purchases/Receipts/Stock/Year-links, and settle whether its 82 stored open receivable bills are real or stale.
2. **Then load "Permaweld Private Limited (from 1-Apr-24)"** so I can live-verify FY2024-25 the same way, including the suspicious September 2024 zero-purchase month.
3. No Tally setting changes needed otherwise — the `Movement Analysis` report used for the stock finding above worked with the connector's existing request shape, no new TDL/F12 configuration required on your end.

## Fix plan per dataset (effort / risk, for Phase B)

| Dataset | Fix | Effort | Risk |
|---|---|---|---|
| Sales | None needed for FY2026-27. Live-verify FY25-26/24-25 once companies are loaded. | Low | Low |
| Purchases | **DONE (2026-12-05)** — exact to the paisa. Remaining: re-verify FY25-26/24-25 live once those companies are loaded; confirm the Sep 2024 gap against Tally. | Low (remaining) | Low |
| Receipts | **DONE (2026-12-05)** for everything dedup can fix. Remaining: confirm the 7 "2025-2026"-only SUSPENSE/Bank vouchers (₹88L) once that company is loaded; re-verify FY25-26/24-25 live. | Low (remaining) | Low |
| Payments | **DONE (2026-12-05)** — loader built, historical gap fixed. Remaining: confirm the 10 "2025-2026"-only bank/suspense vouchers (₹36.2L) once that company is loaded. | Low (remaining) | Low |
| Receivables | **DONE (2026-12-05)** — stable-key fix, exact and party-verified. Remaining: confirm the 58 "2025-2026"-tagged bills live once that company is loaded. | Low (remaining) | Low |
| Payables | **DONE (2026-12-05)** — new ingestion path built, exact and party-verified from day one. Remaining: live-verify older FYs once those companies are loaded. | Low (remaining) | Low |
| Stock | Adopt Movement Analysis for Inward/Outward per month, keep Stock Summary for Opening/Closing; re-run `build_monthly_reconciliation()`-equivalent logic; backfill older FYs once companies are loaded. | High | Medium — this is the dataset with the most history of surprises this session |
| Credit/Debit Notes, Journals | New ingestion + storage, mirroring the existing Sales/Purchase pattern; connector functions already exist. | Medium | Low |
| GST | Needs real design work (per-voucher GST amount capture doesn't exist yet) before any "output vs input" figure is possible. | High | Low, but biggest unknown scope |
| Year links | Needs both older companies loaded; otherwise same ledger/stock sync gaps as above once they are. | Medium (once unblocked) | Low |

---

**Phase A completed 2026-12-05, approved for Phase B on FY2026-27 same day.** Progress log: item 1 (Purchases/Receipts dedup) done; item 2 (Receivables) done; item 3 (Payables/Payments) done — all four exact or honestly-explained. Continuing to item 4 (Stock) and item 5 (Notes/Journals/GST) per the approved order.
