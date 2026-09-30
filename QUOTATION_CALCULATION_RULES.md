# Quotation Calculation Rules (Smart Features Phase 5)

## The complete, existing calculation (unchanged)

```
Line Item Total   = Quantity × Rate                          (Product category, per item)
Service Amount    = Quantity × Rate                          (Service category, flat)
Subtotal          = Σ(Line Item Total)  or  Service Amount
P&F (optional)    = Subtotal × 2%                              (Product category only, checkbox)
Sub Final         = Subtotal + P&F
GST               = Sub Final × 18%   (Karnataka: 9% CGST + 9% SGST; elsewhere: 18% IGST)
Grand Total       = round(Sub Final + GST)
```

Every line above is pre-existing (`fastapi_service/routers/quotation.py::generate()`, `lib/domain/quotation.ts::calcQuotationTotals()`, `components/shared/gst-breakdown.tsx`). Phase 5 changed none of it — it extracted the GST step into a named, reusable function (`calcGst()`) and added a validation layer around the same numbers.

## Why "Calculation Validation" does not include a mismatch check

The Phase 5 brief asked for verification that "Quantity × Rate matches line total" and "Subtotal matches line items." Audited this phase: **this data model has no separately-stored line total, subtotal, or grand total field for those to diverge from.** A line's displayed amount (`item.qty * item.rate`) is *always* computed fresh from the same two fields at render time — there is no independent "amount" the user can edit or that could drift out of sync. Subtotal and grand total are likewise always derived, never separately entered. Building a "mismatch" detector against fields that cannot structurally disagree would be inventing a warning with no real failure mode behind it — explicitly prohibited ("Do NOT fabricate warnings. Every warning must have a traceable reason.").

**What Live Calculation Validation actually checks instead** (`lib/domain/quotation.ts::validateQuotationInputs()`), because these *can* genuinely go wrong given the form's plain `<input type="number">` fields:
- Missing customer name.
- Invalid quantity per line (non-finite or `≤ 0`) — e.g. a blank field coerces to `0`, which would otherwise silently produce a `₹0` line.
- Invalid rate per line (non-finite or `< 0`) — a genuine `0` rate is allowed (a free item is a real, existing possibility the backend already permits: `qty*rate <= 0` is only rejected in aggregate, not per line).
- No line item with a valid `qty × rate` at all (mirrors the backend's own existing "at least one item with price" rule in `POST /generate`, checked earlier and advisory here).
- The equivalent two checks for the Service category's single quantity/rate pair.

If none of the above are true, the panel shows "No validation warnings" — not a fabricated "Calculation matches ✓" claim about a reconciliation that was never actually at risk.

## DATA REQUIRED vs. silently assuming zero

The existing backend already treats a truly empty/invalid item set as a hard error (`HTTPException 400: "Add at least one item with price"`) rather than silently defaulting to zero — Phase 5 preserves this exactly: `validateQuotationInputs()` surfaces the same condition as a warning *before* the user clicks Generate, it does not change what happens if they click Generate anyway (the existing backend validation still runs, unchanged, and still refuses to generate a zero-value quotation).

## GST — reused, not reinvented

`calcGst(value, state, gstPct)` is the same Karnataka-vs-elsewhere split `GstBreakdown` displayed before this phase, character-for-character (see `QUOTATION_DATA_AUTHORITY_REPORT.md`). `QUOTATION_GST_PCT = 18` is a named constant for the existing hardcoded value, not a new rate.

## What is deliberately not calculated

- **Discounts** — no field, no formula. See `QUOTATION_DATA_AUTHORITY_REPORT.md`'s explicit discount decision.
- **Rounding beyond the existing single `round()` to the nearest rupee on the grand total.**
- **Freight/additional charges beyond the existing, optional, flat 2% P&F surcharge.**
