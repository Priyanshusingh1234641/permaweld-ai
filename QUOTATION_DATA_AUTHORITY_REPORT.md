# Quotation Data Authority Report (Smart Features Phase 5)

## Authoritative source decisions — verified live this phase

| Concept | Authoritative source | Status |
|---|---|---|
| Product information | Stock master via `useStockProducts()` (same product list Sales/Invoices use) — the quotation form also accepts free-text product entry | REAL, no full CRM (confirmed unchanged since Phase 5's audit predecessor, `SMART_QUOTATION_AUDIT.md`) |
| Customer information | `ClientCombobox` + `useDataEntryMeta()`'s client list — same source every other domain page uses | REAL |
| Quantity / Rate | User-entered per line item, `QuotationItem.qty`/`.rate` — no external source | User input, not derived |
| GST percentage | Hardcoded `18%`, split CGST+SGST (Karnataka) or flat IGST (elsewhere) — identical in `GstBreakdown`'s existing arithmetic (now `calcGst()`, extracted not changed) and `fastapi_service/routers/quotation.py::generate()`'s existing `0.18`/`0.09` | REAL, existing, unchanged |
| Existing quotation records | `data/quotations/quote_log.json` via `quotation.py::_load_log()` | REAL, the sole store |
| Quotation numbering | `quote_counter.json` via `_peek_quote_no()`/`_commit_quote_no()` | REAL, existing (unmodified — see the pre-existing TOCTOU race documented in `SMART_QUOTATION_AUDIT.md` §8, not touched this phase) |
| PDF generation | `fastapi_service/services/quotation_pdf.py::generate_quotation_pdf()` (reportlab) | REAL, confirmed working live this phase |
| Final quotation totals | `POST /quotation/generate`'s own subtotal/P&F/GST/grand_total computation | REAL, the sole authoritative calculation — never recomputed server-side by Phase 5 |

No new calculation engine was created. `lib/domain/quotation.ts`'s `calcQuotationTotals()` (pre-existing) and the newly-extracted `calcGst()` are **client-side preview math only** — the same arithmetic the backend already performs, mirrored for the UI's live preview exactly as `GstBreakdown` already did before this phase. The backend's `POST /generate` remains the sole authority for what actually gets printed on a PDF and logged; nothing in Phase 5 overrides it.

## GST — not hardcoded by Phase 5, and not changed

The 18% rate, the Karnataka-vs-elsewhere CGST+SGST/IGST split, and the single-HSN-per-quote convention are all **pre-existing**, confirmed unchanged in both `fastapi_service/routers/quotation.py` and the frontend's `GstBreakdown` component. Phase 5 extracted the frontend's inline arithmetic into `calcGst()` (a pure function, `lib/domain/quotation.ts`) so it can be reused by the new Smart Quotation Panel without a second implementation — this is a refactor, not a new rate or rule, verified behavior-identical by `tests/quotation-calculations.test.ts` (11 new tests) and by all pre-existing tests passing unmodified.

## Discount — confirmed still does not exist

Re-verified this phase by inspecting `QuoteItem`/`QuotationRequest` in `fastapi_service/routers/quotation.py`: no discount field exists anywhere in the request model, the log entry shape, or the PDF template. The only discount-related text in the entire system remains the static terms line "Discount: Not Applicable."

**DISCOUNT FEATURE NOT IMPLEMENTED — BUSINESS RULE NOT AVAILABLE.** No discount percentage, field, or calculation was added in Phase 5.

## Duplicate quotation protection — now exists, built on the existing pattern

Confirmed via inspection that `check-duplicate/{sales,billing,tender}` already existed (`fastapi_service/routers/data_entry.py`) with an identical shape (`{found: bool, messages: string[]}`), each combining an exact-reference-number check with a same-client-same-date check, wrapped in a fail-open try/except. Phase 5 adds `check-duplicate/quotation` to the **same router**, in the **same style**, reusing `quotation.py`'s own `_load_log()` rather than a second quotation store. Full detail in `SMART_QUOTATION_DUPLICATE_DETECTION.md`.

## What was never done

- No second product/customer master was created.
- No parallel GST or total calculation exists server-side — `POST /generate`'s math is untouched.
- No discount, rounding rule, freight charge, or additional fee was invented.
- No LLM is used anywhere in calculation, validation, or duplicate matching — everything is deterministic arithmetic or exact/near-exact field comparison, per the explicit Agent Core Integration instruction.
