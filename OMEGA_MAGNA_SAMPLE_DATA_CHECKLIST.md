# Omega/Magna — Sample Data Checklist (for Demo Contact 01)

**Purpose:** before any Omega/Magna normalization code is written, we need one small, real sample export to confirm the actual column names, units, and structure. Per `OMEGA_MAGNA_DATA_READINESS_AUDIT.md` and this phase's own instruction, **no code will be written against guessed columns** — this checklist exists to replace guessing with a real sample.

A small sample is enough — **10–20 rows per entity below is sufficient** to start. It does not need to be a full export.

---

## 1. What is already confirmed (no need to re-discuss)

These are settled by the existing codebase and this phase's own work — listed here only so Demo Contact 01 knows they're already decided, not open questions:

- Every Omega/Magna record will carry an explicit **business unit tag** (`"omega_magna"`) from the moment it's imported, kept completely separate from Valve/TLC/Services figures (`agent_core/omega_magna/contract.py`).
- Customer name matching will reuse Permaweld's existing, already-proven Customer Identity system — no second matching logic.
- Nothing will be imported into existing Permaweld files (`sales_data.xlsx`, `quote_log.json`, `outstanding_data.xlsx`, etc.) — a separate store is built instead.

## 2. Confirmed REQUIRED fields (minimum to do anything at all)

| Entity | Field | Why it's required |
|---|---|---|
| Customer | Customer/party name (exactly as written in the source) | Needed for identity matching — any spelling variant is fine, but the field itself must exist |
| Sale/transaction | Date of transaction | Needed for date-range analysis and the quarterly expense-head comparison |
| Sale/transaction | Product/item name or code | Needed for product-wise contribution |
| Sale/transaction | Quantity | Needed for product-wise contribution and stock-vs-sales comparison |
| Sale/transaction | Unit of quantity (pcs, kg, litres, etc.) | Needed so a quantity is never misread — see Section 4 |
| Stock | Product/item name or code | Needed for closing-stock quantity |
| Stock | Closing quantity | Needed for closing-stock reporting |
| Stock | "As on" date of the stock snapshot | A stock count with no date cannot be trusted or compared |

If ANY of the above is missing from the real sample, say so plainly rather than estimating it — an honest gap is reported back, never filled in with a guess.

## 3. Fields that NEED CONFIRMATION from the real file (do not assume these)

### 3.1 Monetary value on a sale
Does each sale/transaction line carry a rate and/or total amount? If yes: in what currency, and is it inclusive or exclusive of tax?

### 3.2 Product identifiers
Is there a stable product **code** (SKU/item code), or only a free-text product **name**? If both exist, which one is authoritative when they disagree?

### 3.3 Customer identifiers
Is there a customer code/ID in the source, or only a free-text name? Any existing GST number or similar that could help disambiguate two similarly-named customers?

### 3.4 Purchase/import batch references
- Does the source track batches at all? If yes: what is the batch identified by (a batch number string, a lot number, an import/shipment reference, a date-based batch)?
- Is batch tracked per purchase, per stock-in event, or not tracked at the transaction level at all?
- **We are not assuming a batch concept exists until this is confirmed** — `agent_core/omega_magna/contract.py` deliberately has no batch field yet.

### 3.5 Landed-cost components
This is the single biggest unknown — **zero precedent for this exists anywhere in the current Permaweld codebase** (confirmed by a repo-wide search in the readiness audit). Please confirm, if landed cost is tracked at all:
- Is it a single all-in number per unit/batch, or a breakdown (e.g. base cost + freight + customs duty + insurance + clearing/handling charges, each separately)?
- Is it recorded per batch, per purchase order, or allocated to stock after the fact by some other method?
- What currency is the base cost in, if imported (USD, EUR, etc.), and is an exchange rate recorded with it?

**We will not invent a landed-cost formula or structure.** Whatever the real file shows is what gets built.

### 3.6 Closing stock VALUATION (as opposed to quantity)
- Is a stock **value** (not just quantity) available in the source at all?
- If yes, what valuation method produced it (FIFO, weighted average, last purchase cost, standard cost, something else)? This matters because the existing Permaweld stock-value figure (reused nowhere for Omega/Magna) is just a stale passthrough from Tally with no real valuation engine behind it — we do not want to repeat that silently for a second business unit.

### 3.7 Date range
What date range can the sample cover? For the quarterly expense-head analysis (identifying line-item changes greater than 3%) to be meaningful later, **at least two consecutive quarters** of real data will eventually be needed — the initial sample does not need this much, but it's worth knowing early whether that much history exists at all.

### 3.8 Source format and origin
- Is this coming out of Tally (an export/report), a different ERP, or a manual spreadsheet?
- If Tally: **voucher-level Tally exports have no per-item breakdown** (confirmed directly from this codebase's existing Tally integration — a sales/purchase voucher row is only `date, voucher_no, party, vch_type, amount`, nothing itemized). If product-wise contribution and weight/value-% figures are needed, an **item-wise report** (e.g. a Sales Register or Stock Item-wise report) is required instead of a plain voucher list — please confirm which report Demo Contact 01 can actually export.

### 3.9 Product weight
Is weight recorded anywhere in the source (per unit, per line, per product master)? In what unit (kg/g/MT)? If this doesn't exist in the source at all, "product weight % of total sales" cannot be built — better to know that now than assume a field that isn't there.

---

## 4. A note on units — please be explicit

If a quantity column exists, please also confirm the **unit it's measured in** (pieces, kilograms, litres, metres, etc.) even if it seems obvious — a product-wise contribution figure computed in the wrong unit silently produces a wrong percentage, and this is exactly the kind of error that's invisible until someone notices the totals don't add up.

## 5. How to send the sample

- A small real extract is fine (10–20 rows per entity: customer list, sale/transaction lines, stock snapshot, purchase/batch records if they exist). A full export is not needed yet.
- Please keep the original column headers and formats exactly as the source system produces them — don't relabel or reformat columns before sending; the mismatch between what a source *actually* calls a field and what we assume it's called is precisely the risk this checklist exists to avoid.
- Excel or CSV, one file per entity (customers / sales / stock / batches-if-applicable) is preferred over one combined file, but either works.

## 6. What happens after the sample arrives

Per `OMEGA_MAGNA_DATA_READINESS_AUDIT.md` Section 8 and this phase's own scope: once a real sample is in hand, the next step is building `agent_core/omega_magna/normalize.py` against the REAL columns (modeled on the proven `agent_core/tally_history/normalize.py` pattern — read-only, one normalize function per entity, no fabricated field). No AI tool, calculation, or connection to existing Permaweld figures happens before that normalization is proven correct against the real sample.
