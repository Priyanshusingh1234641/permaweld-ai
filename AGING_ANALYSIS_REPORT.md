# AGING_ANALYSIS_REPORT.md

## The bug, precisely confirmed

`smart_accounts.py` line 192 (before fix):
```python
elif "<30" in c or "0-30" in c or "(<30" in c:    col_map[col] = "days_0_30"
```
The real column header text (confirmed by direct inspection this session), lowercased,
is `'(< 30 days )'` — with a space between `(` and `<`, and another before `30`. None of
the three checked substrings (`"<30"`, `"0-30"`, `"(<30"`) appear in that string, so the
`< 30 days` column was never renamed to `days_0_30`, and was silently absent from the
`aging` dict `calculate_outstanding_analysis()` returns — reachable from the live
`GET /api/accounts/outstanding` endpoint. `total_outstanding` was unaffected, since it
sums the `pending_amount` column directly, a separate code path.

## The fix

One additional `or` clause, added, nothing removed:
```python
elif "<30" in c or "0-30" in c or "(<30" in c or "< 30" in c:    col_map[col] = "days_0_30"
```

## Verification — all five required conditions confirmed

1. **Root cause confirmed**: precisely, above, and in `PHASE3_PREFLIGHT_REPORT.md`.
2. **Fix is small**: one additional matching clause, one line.
3. **Total outstanding remains unchanged**: confirmed empirically —
   `total_outstanding: 17,534,732.53` before and after this fix, identical to the paisa
   (also identical to Phase 2.5's verified figure).
4. **All aging buckets independently verified**: computed fresh from the raw source file
   with plain pandas, bypassing `smart_accounts.py` entirely:

   | Bucket | Independent raw calculation | `calculate_outstanding_analysis()` after fix |
   |---|---|---|
   | 0-30 | ₹9,982,856.16 | ₹9,982,856.16 |
   | 30-60 | ₹6,210,312.37 | ₹6,210,312.37 |
   | 60-90 | ₹734,503.00 | ₹734,503.00 |
   | 90-180 | ₹593,723.00 | ₹593,723.00 |
   | 180-360 | ₹13,338.00 | ₹13,338.00 |
   | **Sum of all 5 buckets** | **₹17,534,732.53** | **₹17,534,732.53** |

   The bucket sum reconciles exactly with `total_outstanding` — every rupee of
   outstanding receivable is now accounted for in exactly one aging bucket, with no gap
   and no double-count. This is a stronger correctness signal than matching the total
   alone: it confirms the aging breakdown, not just the aggregate, is now trustworthy.
5. **Regression tests pass**: full existing suite (81 tests: 40 Phase 1 + 35 Phase 2 +
   6 Phase 2.5) re-run after this fix — all still pass. New Phase 3 tests covering this
   fix specifically are in `tests/test_aging_fix.py` (see `PHASE3_COMPLETION_REPORT.md`
   for the full test list).

## Aging analysis status for the Outstanding Agent

**AVAILABLE** — not marked `UNAVAILABLE_PENDING_FIX`. All 5 real aging buckets
(0-30, 30-60, 60-90, 90-180, 180-360 days) are now correctly populated and independently
verified to reconcile with the total. No `360+` bucket exists in the current source
data (unchanged fact from Phase 2.5 — not a bug, the file simply has no bills that old
right now). `agent_core/agents/outstanding_agent.py`'s `AGING_ANALYSIS` capability uses
this corrected data directly.
