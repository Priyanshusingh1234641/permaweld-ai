# Data Entry Audit

MASTER TASK v3, Part 1, deliverable #3. Read-only research — every manual data-entry flow in
the app (forms, uploads — not read-only display/report pages), what it stores, and where the
same data is probably already entered a second time elsewhere (Excel or Tally).

## Summary table

| Flow | Page / component | Role(s) | Storage | Also in Tally? | Typing effort |
|---|---|---|---|---|---|
| Sales Entry | `/data-entry` → Sales Entry tab | desk1, md | `data/desk1_sales/sales_data.xlsx` | **Yes** — real Tally sales vouchers | High |
| Billing Entry | `/data-entry` → Billing Entry tab | desk3, md | `data/desk3_accounts/billing_data.xlsx` | **Yes** — Tally sales/receipts | High |
| Tender Entry | `/data-entry` → Tender Entry tab | desk2, md | `data/desk2_tender/tender_data.xlsx` | No — tenders aren't in Tally | High |
| Tender Submission Log | `/data-entry` → Submission Log tab | desk2, md | `data/desk2_tender/tender_submissions.xlsx` | No | Medium |
| Stock In | `/data-entry` → Stock In tab | desk4, md | `data/stock/stock_entries.xlsx` (Type=IN) | Partially — Tally has stock vouchers if entered there | Medium |
| Stock Dispatch | `/data-entry` → Stock Dispatch tab | desk4, md | `data/stock/stock_entries.xlsx` (Type=OUT) | Partially | Medium |
| Outstanding Update (payment received) | `/data-entry` → Outstanding Update tab | desk3, md | `data/desk3_accounts/outstanding_entries.xlsx` | **Yes** — Tally receipts | Low–Medium |
| New Quotation | `/quotations` → New Quotation tab | md, desk1, desk2 | `data/quotations/quote_log.json` (+ generated PDF) | No | High |
| New Invoice | `/invoices` → New Invoice tab | md, desk1 | `data/sales_invoices.json`, auto-deducts `data/stock_transactions.json` | **Yes, and this is the riskiest overlap** — see below | High |
| Log Visit | `/visits` → Log Visit tab | md, desk1 | `data/visits/client_visits.xlsx` | No | Medium |
| Sales/Dispatch Excel Import | `/stock` → Sales tab → "Import Sales/Dispatch Excel" | md, desk1 | same sales register as Sales Entry (`sales_data.xlsx`) | Yes (same overlap as Sales Entry, but bulk) | Low (bulk upload, not typing) |
| Dispatch Ledger confirm | `/stock` → Sales tab → Dispatch Ledger | md, desk4(?) | writes a confirmed stock movement once a reviewed row is approved | Partially | Very low (click-to-confirm, not typing) |
| Collection task status | `/outstanding` → Collection Intelligence | md, desk3 | collection task store | No | Very low (status buttons) |
| User management | `/admin/users` | md | user store | No | Low |

Purchase History (`/purchase-history`) and Live Tally (`/tally`) are **read-only** — not entry
flows — left out of the table above on purpose.

---

## The one real double-entry risk worth flagging first: Invoices

`/invoices` → New Invoice generates an invoice **inside this app** (own number sequence,
`data/sales_invoices.json`) and **auto-deducts stock** (`data/stock_transactions.json`) the
instant it's saved. If the same sale is *also* later entered/synced from Tally (which is the
real system of record for invoices), you now have two invoice records for the same sale and
stock deducted twice for the same dispatch. Part 2's reconciliation work (dispatch ↔ invoice
mismatch detection) needs to specifically check this pair of files against Tally, and Part 7's
"which app forms become read-only views" decision should put this flow at the top of the list.

## Sales/Billing/Tender Entry: a second, independent writer already exists

`fastapi_service/routers/data_entry.py`'s own comment on `/sales` says the save uses "the same
Excel header names the still-running Streamlit app writes, so both apps append to the same 'New
Entries' sheet with a consistent schema" — i.e. there is a **second, still-running legacy
Streamlit app** (`login_dashboard.py`) that can also write to the exact same
`sales_data.xlsx` / `billing_data.xlsx` / `tender_data.xlsx` files this Next.js app writes to.
Same file, two front doors — not duplicate data by itself, but a real risk if both are used by
different people at the same time (no lock, no "who's editing this" signal). Worth deciding in
Part 7 whether the Streamlit app should be retired once the Next.js forms are trusted.

## Pre-existing uncommitted work (do not refactor without asking — per Part 7's own instruction)

Three flows exist in the working tree but are **untracked, never committed** (confirmed via
`git status`): the Sales Import panel (`components/stock/sales-import-panel.tsx`,
`hooks/use-sales-import.ts`), the Dispatch Ledger panel (`components/stock/
dispatch-ledger-panel.tsx`, `hooks/use-dispatch-ledger.ts`), and the Purchase History page
(read-only, listed above only for completeness). Part 7 explicitly says "review it, list
issues, ask me before changing its logic" — so just the facts here, no judgment on quality:

- **Sales Import**: upload an Excel file → server-side preview classifies every row
  new/duplicate/conflict/rejected/skipped → a second "commit" call re-validates the same file
  fresh (never trusts the preview) and appends the new rows to the same sales register Sales
  Entry writes to. Already has a real review-before-write gate — this is the "finish/commit"
  candidate Part 7 names directly.
- **Dispatch Ledger**: a confirm-only surface over rows the Sales Import already created in a
  "pending confirmation" state (plus flags for insufficient stock / unmapped product / ambiguous
  product / "reconciliation required"). No free-typing fields — the user reviews and clicks
  Confirm; the balance is recomputed server-side on confirm, never trusted from the client. This
  already follows the global "writes need a human tap" rule.

## Existing smart-form infrastructure already available to reuse (Part 7)

- `ClientCombobox` (`components/shared/client-combobox.tsx`) — used by Sales Entry, Outstanding
  Update, Visit Tracker; backed by the aggregated client list (`_get_client_list()` in
  `data_entry.py`, itself pulling from sales/tender/billing/quotations).
- Live duplicate-check endpoints already exist per entry type: `/api/data-entry/check-duplicate/
  {sales,billing,tender,quotation,outstanding}` — called live as the user types (see
  `useDuplicateCheck` in `sales-entry-form.tsx`).
- `GstBreakdown` (`components/shared/gst-breakdown.tsx`) — computes CGST+SGST vs IGST live from
  state + GST% as the user types, already used by Sales Entry.

None of the OTHER entry forms (Billing, Tender, Quotation, Invoice, Stock In/Out) currently use
the duplicate-check or GST-breakdown helpers even though the backend duplicate-check endpoints
already exist for billing/tender/quotation — a real "apply what already exists everywhere" gap
for Part 7.

## Validation present today

Mostly client-side `required`/number-range only (e.g. Sales Entry's GST % is clamped 0–28 in the
UI) plus server-side Zod schemas on the Express layer (`dataEntry.routes.ts`) that re-check
required fields and numeric minimums — but **no GSTIN format check, no state ↔ GST-type
cross-check, no customer-duplicate-alias detection** anywhere yet (Part 7 item 2 asks for
exactly these).

## Typing-effort ranking (most to least typing per entry)

1. **New Invoice / New Quotation** — full line-item tables (desc/qty/unit/rate per row), company
   address block, GST fields — the heaviest forms in the app.
2. **Sales Entry / Billing Entry / Tender Entry** — 9–13 fields each, single row per entry.
3. **Log Visit** — 10 fields, mostly free text (discussion/outcome).
4. **Tender Submission Log / Outstanding Update** — 6–8 fields, more dropdowns than free text.
5. **Stock In / Stock Dispatch** — 7–10 fields, several dropdowns (category, product).
6. **Sales/Dispatch Excel Import** — bulk, effectively zero typing once the Excel exists.
7. **Dispatch Ledger confirm, Collection task status, User management role edits** — click-only
   or a handful of fields.
