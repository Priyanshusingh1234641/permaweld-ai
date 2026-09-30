# Stock Reconciliation Rules (Smart Features Phase 4)

## What is compared

**Expected Stock** = Opening Stock (`qty_in`, live Excel) − Verified Dispatched Quantity (Dispatch Log), computed only when both are known for a product.

**Actual Current Stock** = the entered Balance (`current_stock`, live Excel) — always authoritative, regardless of this check's result.

**Difference** = Actual − Expected. `MATCHED` if `|difference| < 0.01`, else `DISCREPANCY DETECTED`.

This is exactly the formula `SMART_STOCK_DATA_AUDIT.md` established is **not reliable as a way to derive current stock** — it is used here purely as a **check**, never to compute or override `current_stock`. The entered Balance is never modified.

## Why a discrepancy is not automatically "an error"

Live-verified this phase against real data: of 140 products, 121 matched and 19 showed a discrepancy — e.g. "Omega 77": expected −15 (a negative expected value, itself a sign the formula doesn't hold universally), actual 435, difference +450. Per `InventoryAgent`'s own existing `SLOW_MOVING` caveat (reused verbatim here): the ~115-row Dispatch Log only covers a limited window, so an entered Balance can legitimately reflect real-world adjustments (returns, physical stock counts, corrections, dispatches before the log's coverage began) that the log does not capture. **A discrepancy is reported as data, not flagged as a defect.**

## What is never done

- The entered Balance is never overwritten to match the calculated Expected Stock.
- A discrepancy is never hidden, averaged away, or silently resolved.
- Products where Opening, Dispatched, or Current Stock is missing are excluded from the check entirely (`unavailable_for_check_count`) rather than assigning them a fabricated `0` or `MATCHED` status.

## Result shape

```json
{
  "products_checked": 140,
  "matched_count": 121,
  "discrepancy_count": 19,
  "unavailable_for_check_count": 0,
  "discrepancies": [
    {"product": "Omega 77", "expected_stock": -15.0, "actual_current_stock": 435.0, "difference": 450.0, "status": "DISCREPANCY DETECTED"}
  ]
}
```

Only the top 50 discrepancies (by absolute difference) are returned in the `discrepancies` list to keep the payload bounded; `discrepancy_count` always reflects the true total.

## Relationship to Smart Stock Alerts

The `stock_data_discrepancy` alert (see `OUTSTANDING_ALERT_RULES.md`'s stock analog, defined in `agent_core/stock_intelligence/stock_alerts.py`) fires whenever `discrepancy_count > 0`, at `MEDIUM` severity (informational — per the "not necessarily an error" framing above, this is never escalated to HIGH/CRITICAL by this check alone). This is the reconciliation feature's own output surfaced as an alert — not a second data source fetched to manufacture a warning.
