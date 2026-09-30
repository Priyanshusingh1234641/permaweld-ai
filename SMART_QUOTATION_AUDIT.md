# Smart Quotation Automation — Architecture Audit

Read-only audit. Source: `fastapi_service/routers/quotation.py` and `fastapi_service/services/quotation_pdf.py`, read in full this session; `server/src/routes/dataEntry.routes.ts` (duplicate-check pattern) confirmed via grep this session; Quotation frontend (`ClientCombobox`, `QUOTATION_ROLES`) as migrated in Batch 2.

## 1. Existing quotation workflow

`fastapi_service/routers/quotation.py` exposes: `GET /next-number`, `GET /history`, `POST /generate`, `GET /download/{quote_no}`, `DELETE /{quote_no}`. This is a real, working, already-migrated flow (Batch 2) — not something to rebuild.

## 2. GST calculation

```python
is_igst = body.client.state.strip().lower() != "karnataka"
gst_amt = sub_final * 0.18 if is_igst else sub_final * 0.09 * 2
```

Interstate clients get flat 18% IGST; Karnataka clients get the same 18% total, correctly split into 9% CGST + 9% SGST. Both paths use a single **hardcoded 18% rate** and a single HSN code (`34031900`, from the fixed `QUOTE_TERMS_DEFAULT` terms text) for the entire quote — there is no per-line-item GST rate or HSN lookup. Any "smart" GST suggestion must not silently introduce per-item rates; that would change existing business logic.

## 3. Discount calculation

**Does not exist.** `QuoteItem`/`QuotationRequest` have no discount field anywhere in the Pydantic models, and the only discount-related content in the whole route is the static terms string `"Discount: Not Applicable"`. Any Smart Quotation discount feature is genuinely new logic, not a wrapper around something already built — it must be scoped and approved as new business logic, not "automation of an existing calculation."

## 4. Total calculation

```
subtotal = Σ(qty × rate)
P&F (optional) = 2% of subtotal, added as its own line item (HSN 998549)
sub_final = subtotal + P&F
GST = sub_final × rate (per §2)
grand_total = round(sub_final + GST)   # rounded to nearest rupee, no other rounding rule
```

This is the complete calculation. No other fees, freight, or rounding conventions exist.

## 5. PDF generation

Real and working: `fastapi_service/services/quotation_pdf.py::generate_quotation_pdf()` — a reportlab-based two-page generator (content page + T&C page), relocated verbatim from `login_dashboard.py`'s original Streamlit implementation. Same visual format and branding as the legacy app; this is a genuine, non-trivial existing capability, not something to reimplement.

## 6. Customer / product lookup

Reuses the existing `ClientCombobox` component and the real customer/product master data, exactly as the Sales/Tender/Invoices pages already do. Per the Batch 5 Customer Lookup audit finding, there is no full CRM in this codebase — nothing here should invent one; the existing lookup is sufficient for quotation drafting.

## 7. Duplicate quotation protection

**Confirmed: does not exist for quotations.** By contrast, `server/src/routes/dataEntry.routes.ts` already implements the exact pattern needed — `/check-duplicate/sales`, `/check-duplicate/billing`, and `/check-duplicate/tender`, each proxying to a corresponding FastAPI `/data-entry/check-duplicate/*` endpoint. This is an established, working pattern in this codebase; it was simply never extended to Quotation. This is the single clearest, lowest-risk Smart Quotation opportunity: add a `/check-duplicate/quotation` endpoint following the same shape (e.g. same client + same item set within the same day), rather than inventing a new duplicate-detection mechanism.

## 8. A latent issue worth flagging (not a new bug introduced by this audit)

`_peek_quote_no()` and `_commit_quote_no()` each independently re-read `quote_counter.json` and compute `last_num + 1`. Two concurrent `POST /generate` calls could both peek the same next number before either commits, producing two quotes sharing one `quote_no`. This is a pre-existing race condition, out of scope to fix during a read-only audit — but any automation that increases how often quotations are generated concurrently (e.g., a bulk/automated draft flow) would make it more likely to surface, so it is worth the user's awareness before Smart Quotation work begins.

## 9. What can be automated safely without changing existing business logic

| Idea | Safe? | Why |
|---|---|---|
| Duplicate-quote warning before generating | **Yes** | Purely additive read-check, mirrors the existing dataEntry pattern (§7); never touches GST/total math |
| AI-drafted quote outline (item list/description suggestions) that a human reviews and edits before clicking the existing Generate | **Yes, with review gate** | The existing `/generate` still computes GST/PF/total exactly as today; AI only ever proposes line items, never sets rate/qty/discount and skips human review |
| Auto-fill client/product from history via existing lookup data | **Yes** | No calculation change, purely a UI convenience over the existing master data |
| AI-set discount or AI-modified GST/total | **No** | Discount doesn't exist today (§3) and GST/total are fixed business logic (§2, §4) — this would be new/changed business logic requiring explicit user sign-off, not an automation of something existing |
| Auto-submitting a generated quotation without human confirmation | **No** | Every existing quotation in this codebase today requires a human click on the existing form; an automated flow that skips this would be a new capability requiring explicit approval design (see `VOICE_COMMAND_ARCHITECTURE.md` §"Confirmation requirements" for the identical rule applied to the voice-triggered version of this same action) |
