# DATA_AUTHORITY_FINAL_AUDIT.md — Part 7

## The rule

`OutstandingAgent` / the Phase 2.5-corrected `smart_accounts.py` is the
**sole authoritative source** for outstanding totals, system-wide. A
separate SQLite forecasting pipeline (`data/permaweld.db`'s `outstanding`
table, surfaced only through `ForecastingAgent`'s `TREND_PROJECTION`) may
disagree, and must never be averaged, merged, or silently substituted for
the authoritative figure.

## Verified authoritative value (live, this session)

**₹17,534,732.53** — `smart_accounts.calculate_outstanding_analysis()`,
re-confirmed by direct call this session, matching every prior phase back
to Phase 2.5 to the paisa.

## Every code path that touches "outstanding," audited this session

| Path | Source | Authoritative? | Status before this phase | Status now |
|---|---|---|---|---|
| `smart_accounts.calculate_outstanding_analysis()` | `data/desk3_accounts/outstanding_data.xlsx`, "Bills Receivable" sheet, `header=0` | **YES** | Correct (Phase 2.5 fix) | Correct, unchanged |
| `agent_core` OutstandingAgent/FinancialAgent (via `_shared_financial_data.py`) | `utils/outstanding_loader.py`'s sheet2 (category pivot) | Uses the authoritative figure exactly | Correct since Phase 2 (deliberately routed around the then-known bug) | Correct, unchanged |
| `insight_combiner.check_outstanding_discrepancy()` | compares OutstandingAgent's total against `ForecastingAgent.trend_projection`'s SQLite-derived figure | Enforces the rule in code | Correct since Phase 5 | **Re-verified live this session** (see below) |
| `fastapi_service/routers/overview.py` | `smart_accounts.load_outstanding()`, with a fallback to `utils.outstanding_loader`'s **sheet1** only if the primary call raises | Correct in the normal path | Correct (primary path), silent-wrong-number-on-exception risk in the fallback (pre-existing, not touched) | Unchanged — flagged below |
| `fastapi_service/routers/client.py` (per-client outstanding lookup) | `utils.outstanding_loader.load_outstanding()`'s **sheet1** directly | **NO — was broken, not just non-authoritative** | **CONFIRMED BROKEN**: sheet1 had an identical, unfixed `header=1` bug (`OUTSTANDING_BUG_ROOT_CAUSE.md`'s twin) — every client's outstanding lookup silently returned 0/missing | **FIXED this session** — see below |
| `fastapi_service/routers/alerts.py` ("Critical (>360d)" outstanding alert) | same sheet1 | Same bug, same fix | Broken (alert never fired, for the wrong reason) | Fixed — alert still never fires, now for the *correct* reason (no >360-day bucket exists in current data) — verified this does not create a surprise alert flood |
| `fastapi_service/routers/predictions.py` (`_predict_cash_flow`'s `critical_amt`) | same sheet1 | Same bug | Broken, but numerically inert (always 0, `critical_amt` filters on a bucket that never existed) | Fixed at the source; output unchanged (still 0) — verified, not assumed |
| `rag_manager.py::_load_outstanding_chunks` | same sheet1 | Same bug | RAG chunks for outstanding were always empty | Now populated with real per-client data (incidental benefit, not this phase's target) |
| `login_dashboard.py` (legacy Streamlit, not part of the live stack) | same sheet1, several places | Same bug | Broken in the legacy app too | Fixed incidentally (same shared module) |

## The bug found and fixed this session

`utils/outstanding_loader.py` line 26 had the **exact same** header-row
bug `smart_accounts.py` had before the Phase 2.5 fix — `xl.parse(sheet,
header=1)` treated the true header row (index 0) as data, so every column
name in `sheet1` (client-wise) became a literal data value, and
`total_outstanding`/`client_name`/every aging column was never created.
Unlike `smart_accounts.py`'s twin bug, this one was **not** silently
routed around by every consumer — three live FastAPI endpoints
(`client.py`, `alerts.py`, `predictions.py`) read `sheet1` directly and
inherited the bug. This was flagged as a known, deferred risk in every
phase's completion report since Phase 2.5 ("`utils/outstanding_loader.py`'s
own identical header bug ... remains unfixed") but never fixed, because no
prior phase's charter included general bug-fixing.

**Fix**: `header=1` → `header=0` (one line, identical shape to the Phase
2.5 fix). **Verified**: `sheet1`'s `total_outstanding` now sums to
₹17,534,732.53 — matching the authoritative source and `sheet2`'s
independent pivot total to the paisa. **Impact scoped precisely**:
`client.py`'s per-client lookup changes from always-empty to real data
(the only externally-visible behavior change); `alerts.py`'s "Critical
(>360 days)" check and `predictions.py`'s `critical_amt` are numerically
unaffected (confirmed: this data source has no `>360 days` column at all,
so both remain 0 before and after — no surprise alert flood). Regression
test: `tests/test_outstanding_loader_fix.py` (7 tests, passing). Full
backend suite re-run: 318/318 passing. See `PHASE9_COMPLETION_REPORT.md`
§"Bugs Fixed" for the Part 19 policy checklist applied to this decision.

## Discrepancy display — live-verified this session, unaffected by the fix

Re-ran the exact Phase 5/7 discrepancy scenario
(`sales_intelligence_agent`+`inventory_agent`+`outstanding_agent`+
`forecasting_agent`, explicit workflow) live against the fresh backend:

```
authoritative_outstanding_total: 17534732.53
warning: OUTSTANDING_DATA_SOURCE_DISCREPANCY
  authoritative_source: "outstanding_agent (smart_accounts.py, Phase 2.5-corrected)"
  authoritative_value: 17534732.53
  non_authoritative_source: "forecasting_agent.trend_projection (data/permaweld.db SQLite 'outstanding' table)"
  non_authoritative_value_description: "Rs 245.0L outstanding — Rs 6.2L over 90 days"
```

Never averaged, never merged — the authoritative value alone feeds every
downstream correlation (`liquidity_risk`, etc.), the non-authoritative
figure is reported for transparency only. This is enforced in code
(`insight_combiner.py::check_outstanding_discrepancy()`), not by
convention, and was completely unaffected by this session's
`utils/outstanding_loader.py` fix (different module, different code path —
verified by re-running this exact test after the fix).

**One pre-existing, cosmetic, unfixed issue re-confirmed**: the non-
authoritative description string still renders with a mojibake character
(`Rs 245.0L outstanding � Rs 6.2L over 90 days` — the em-dash mis-encodes
over the wire). Documented since Phase 5 as cosmetic-only, never used
arithmetically; unchanged, not this phase's concern to fix (out of scope —
no confirmed live business impact beyond the display glitch).

## Frontend handling (`next-app/`, Phase 8)

`components/shared/discrepancy-warning.tsx` deliberately shows only a
**generic** "DATA SOURCE DISCREPANCY FLAGGED" banner naming the
authoritative source by policy — never the two figures — because
`ApprovalContext` (what the production Approval/Insights Center actually
reads) never receives the structured warning object, only a text
reference (`"N data-source warning(s) attached"`). Re-confirmed accurate
this session by re-reading the exact code path; no change needed.

## Working-capital caveat (new finding this phase)

`smart_accounts.calculate_working_capital()`'s `receivables` field is
**not** the same calculation as `calculate_outstanding_analysis()`'s
`total_outstanding` — it's derived from `load_all_billing()`'s
`outstanding_amount` column instead (confirmed in
`OUTSTANDING_BUG_ROOT_CAUSE.md`'s own investigation, re-verified this
session still true). Both are real, but they answer *slightly* different
questions (aggregate receivables from the billing register vs. the
bills-receivable workbook) and can legitimately differ. Neither page nor
API currently displays both side-by-side, so no discrepancy-display gap
exists today — flagged here so a future feature that *does* show both
together applies the same "never average, always label" discipline this
audit exists to protect.

## Conclusion

The Data Authority rule holds everywhere it is exercised, with one
genuine, now-fixed exception (the three endpoints reading
`utils/outstanding_loader.py`'s `sheet1` directly, which were returning
wrong/empty data rather than a labeled discrepancy — arguably a worse
failure mode than a disagreement, since it looked like a valid zero, not a
missing value). No averaging, merging, or silent substitution was found
anywhere in the current codebase.
