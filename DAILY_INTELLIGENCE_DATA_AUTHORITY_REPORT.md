# Daily Intelligence — Data Authority Report (Smart Features Phase 1)

This report documents every data-authority decision made while building the Daily Business Intelligence summary, including one genuine new finding surfaced during implementation (not present in the original 7 audit documents) and one correction to `SMART_STOCK_DATA_AUDIT.md`.

## 1. Outstanding — the authoritative figure, reconfirmed live

`smart_accounts.calculate_outstanding_analysis()` remains the sole authoritative outstanding source. Live-verified this phase, both via a direct Python call and via a real HTTP request to the running FastAPI server:

```
outstanding total: 17534732.53
```

This is the exact figure the composed Daily Summary shows, via `OutstandingAgent.TOTAL_OUTSTANDING` — no parallel calculation. `tests/test_smart_phase1_daily_summary.py::test_outstanding_total_matches_authoritative_source_exactly` asserts this equality directly against `smart_accounts.calculate_outstanding_analysis()`, not against a hardcoded number, so the test stays correct if the underlying data changes.

## 2. New finding: a fifth outstanding-shaped code path exists — and was deliberately excluded

While composing the summary, `BusinessMonitoringAgent`'s `outstanding` signal was found to read `agent_core/agents/_shared_financial_data.py::load_correct_outstanding()`, which is **not** `smart_accounts.calculate_outstanding_analysis()` — it reads a separate, pre-built pivot sheet via `utils/outstanding_loader.py`. That function's own docstring claims `smart_accounts.calculate_outstanding_analysis()` "is confirmed broken (always returns 0)" — but this is a **stale comment**: it describes a bug from before Phase 2.5's fix, which `OutstandingAgent`'s own docstring confirms was applied. The comment was never updated after the fix.

**Verified live this session** (both functions called directly, same moment):

```
load_correct_outstanding() total:        17534732.53
calculate_outstanding_analysis() total:  17534732.53
```

The two paths currently agree exactly. This is not the fourth-non-authoritative-figure situation documented in `OUTSTANDING_INTELLIGENCE_AUDIT.md` (that document's 4-figure table is unchanged and still accurate) — this is a fifth, *independent computation of the same authoritative number*, which happens to match today.

**Design decision:** the Daily Summary composer (`fastapi_service/routers/agent_core_test.py::daily_summary`) deliberately does **not** request `BusinessMonitoringAgent`'s `"outstanding"` signal (nor its `"inventory"` signal, which duplicates `InventoryAgent`'s summary via the identical `get_stock_summary()` call). Requesting it would put two independently-computed "total outstanding" figures on one screen. They agree today, but nothing prevents future drift between the two Excel-reading code paths — and the Data Authority Rule says a discrepancy must be surfaced, not silently trusted to stay in sync. Showing the number exactly once, from `OutstandingAgent`, avoids the risk entirely rather than requiring an ongoing discrepancy check between two paths that reach the same number by different means.

`tests/test_smart_phase1_daily_summary.py::test_business_monitoring_never_asked_for_redundant_outstanding_or_inventory_signals` structurally enforces this — it will fail if a future change re-adds either signal to the composed request.

This finding does not rise to a "genuine bug requiring a fix" per the task's stop-and-document rule: both code paths currently produce the correct, identical, authoritative number. Nothing was changed. The only action taken was an implementation-time design choice (excluding the redundant signal) plus this disclosure — no business logic was touched.

## 3. Correction to SMART_STOCK_DATA_AUDIT.md §8

The original Smart Features audit stated that `agent_core/agents/_shared_inventory_data.py::stock_sqlite_freshness_warning()` checks "the stock Excel file's own mtime." This was incorrect and has been corrected in that document. The function actually checks the mtime of `data/permaweld.db` — the separate, already-known-STALE SQLite database that holds only the monetary stock-VALUE figure. It has no relationship to the live Excel stock source at all.

**Practical consequence for this phase:** there is no freshness check anywhere in this codebase for the live Excel stock source (`data/stock/*.xlsx`, matched by a glob for several possible filenames — not even one canonical file to take an mtime of). The Daily Summary therefore:
- Shows `stock_value_sqlite_freshness_warning` labeled explicitly as covering only the stale SQLite stock-**value** figure (which the summary does not otherwise display), never implying it covers the live current-stock/low-stock counts shown next to it.
- Does not fabricate a new freshness check for the live stock source. No such check exists; none was invented.

## 4. "Today's sales" — why it is not a literal calendar-day filter

The sales register (`utils/sales_loader.py`) is not guaranteed to carry same-day entries — live-verified this session, its most recent recorded row is **2026-06-10**, 86 days before today (2026-09-04). A naive `WHERE date = today` filter would silently show "₹0 sales today," which reads as "zero sales occurred" when the real situation is "the register hasn't been updated that recently." `compute_most_recent_sales_day()` (`fastapi_service/services/daily_summary.py`) instead reports revenue for the actual most recent recorded day, labels it by that real date, and sets `is_today: false` with an explicit note when it differs from the calendar date — so the dashboard says "Most Recent Sales (2026-06-10)" rather than a misleading "Today's Sales: ₹0." This is a filter over the exact dataframe `SalesIntelligenceAgent` already loads, not a new calculation.

## 5. "Change since yesterday" — confirmed still unavailable, not fabricated

Per Phase 1's explicit scope, no historical snapshot infrastructure was built. `OutstandingAgent.TREND_ANALYSIS` continues to return `DATA_NOT_AVAILABLE`, and the composed briefing surfaces this verbatim: *"Change since yesterday: DATA NOT AVAILABLE (no historical snapshot exists yet — planned for a later phase)."* No "since yesterday" figure is computed anywhere in this phase's code.

## 6. Standing rule, unchanged

The four-figure outstanding table from `OUTSTANDING_INTELLIGENCE_AUDIT.md` is unchanged and remains the reference: only the authoritative figure (₹17,534,732.53) is shown in the Daily Summary; the SQLite `outstanding` table, Predictions Cash Flow figure, and Working Capital figure are not fetched by this feature at all.
